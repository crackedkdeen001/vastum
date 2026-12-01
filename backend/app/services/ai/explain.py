"""BE-AI-06: wording for recommendations. The language model only words numbers computed by
the rules; a reply is discarded for the template when it is not JSON, too long, or contains
any number that is not in the evidence. The job never waits long on the model: each call has
a timeout, calls are spaced for the free tier, and there is a cap per run.
"""
import asyncio
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.core.config import Settings

log = logging.getLogger("app.ai.explain")

TITLE_MAX, EXPLANATION_MAX = 80, 300
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")

PROMPT = """You write short notes for hospital stock managers in Nigeria.
Write a title (under 80 characters) and an explanation (under 300 characters) for the
recommendation below. Rules:
- Use only the numbers given below, written exactly as given (naira amounts as in "display").
- Do not calculate, estimate or round any new number. Do not use percentages.
- Say what to do about the stock (use first, transfer, pause or place orders, investigate).
- No medical advice.
Reply as JSON: {{"title": "...", "explanation": "..."}}

Recommendation type: {type}
Item: {item}
Department: {department}
Evidence: {evidence}
Display: {display}"""


@dataclass(frozen=True)
class ExplainInput:
    type: str
    item_name: str | None
    department_name: str | None
    evidence: dict


def naira(kobo: int) -> str:
    whole, part = divmod(int(kobo), 100)
    return f"₦{whole:,}" + (f".{part:02d}" if part else "")


def _display(item: ExplainInput) -> dict:
    return {key: naira(value) for key, value in item.evidence.items()
            if key.endswith("_kobo") and isinstance(value, int)}


def prompt_for(item: ExplainInput) -> str:
    return PROMPT.format(type=item.type, item=item.item_name or "-",
                         department=item.department_name or "-",
                         evidence=json.dumps(item.evidence, sort_keys=True),
                         display=json.dumps(_display(item), ensure_ascii=False))


# ---- number check ---------------------------------------------------------------------

def _as_number(token: str) -> Decimal | None:
    try:
        return Decimal(token.replace(",", ""))
    except InvalidOperation:
        return None


def _allowed(item: ExplainInput) -> set[Decimal]:
    allowed: set[Decimal] = set()

    def add_text(value: str) -> None:
        allowed.update(n for n in map(_as_number, _NUMBER.findall(value)) if n is not None)

    def walk(key: str, value) -> None:
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, int | float):
            allowed.add(Decimal(str(value)))
            allowed.add(Decimal(round(value)))
            if key.endswith("_kobo"):
                allowed.add(Decimal(int(value)) / 100)
                allowed.add(Decimal(round(value / 100)))
        elif isinstance(value, str):
            add_text(value)
        elif isinstance(value, dict):
            for k, v in value.items():
                walk(k, v)
        elif isinstance(value, list):
            for v in value:
                walk(key, v)

    walk("", item.evidence)
    for name in (item.item_name, item.department_name):
        if name:
            add_text(name)
    return allowed


def check_reply(raw: str, item: ExplainInput) -> tuple[str, str] | None:
    try:
        data = json.loads(raw)
        title, explanation = str(data["title"]).strip(), str(data["explanation"]).strip()
    except (ValueError, TypeError, KeyError):
        return None
    if not (0 < len(title) <= TITLE_MAX and 0 < len(explanation) <= EXPLANATION_MAX):
        return None
    if "%" in title + explanation:
        return None
    allowed = _allowed(item)
    for token in _NUMBER.findall(title + " " + explanation):
        number = _as_number(token)
        if number is None or number not in allowed:
            return None
    return title, explanation


# ---- templates ------------------------------------------------------------------------

def _fit(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _titled(pattern: str, name: str) -> str:
    """Shorten the item name, never the numbers, to keep the title within the limit."""
    room = TITLE_MAX - len(pattern.replace("{name}", ""))
    if len(name) > room:
        name = name[: max(room - 1, 1)].rstrip() + "…"
    return pattern.replace("{name}", name)


def template_text(item: ExplainInput) -> tuple[str, str]:
    e, name = item.evidence, item.item_name or "this item"
    if item.type == "REORDER":
        title = _titled(f"Reorder {{name}}: {e['order_qty']} units", name)
        text = (f"{e['on_hand']} in-date units on hand are at or below the reorder point of "
                f"{e['reorder_point']} (lead time {e['lead_time_days']} days, safety stock "
                f"{e['safety_stock']}). Order {e['order_qty']} units to cover the lead time "
                f"and the month after.")
    elif item.type == "EXPIRY_RISK":
        first = e["batches"][0]
        state = "expired on" if first["expired"] else "expires"
        title = _titled(f"{naira(e['at_risk_value_kobo'])} of {{name}} may expire unused", name)
        text = (f"{e['at_risk_qty']} units will not be used before expiry at the forecast "
                f"{e['weekly_forecast']} a week. Batch {first['batch_number']} {state} "
                f"{first['expiry_date']}. Use these first, transfer them to another "
                f"department, or pause reordering.")
    elif item.type == "OVERSTOCK":
        title = _titled("Pause orders for {name}", name)
        cover = (f"cover {e['weeks_of_cover']} weeks of forecast use"
                 if e["weeks_of_cover"] is not None else "have no forecast use")
        text = (f"{e['on_hand']} units on hand {cover}. Keeping {e['keep_qty']} is enough; "
                f"the other {e['excess_qty']} units ({naira(e['excess_value_kobo'])}) are "
                f"excess. Pause orders until stock comes down.")
    else:  # WASTE_ANOMALY
        where = f" in {item.department_name}" if item.department_name else ""
        title = _titled(f"Waste spike: {{name}}{where}", name)
        text = (f"Waste in the week of {e['week_start']} was {naira(e['waste_value_kobo'])}, "
                f"against an average of {naira(e['previous_mean_kobo'])} over the previous "
                f"{e['weeks_compared']} weeks. Check for expired, damaged or mishandled stock.")
    return _fit(title, TITLE_MAX), _fit(text, EXPLANATION_MAX)


# ---- the model ------------------------------------------------------------------------

Generate = Callable[[str], Awaitable[str]]


class ModelExplainer:
    """One per run: holds the call budget and spacing."""

    def __init__(self, generate: Generate, *, max_calls: int, min_interval: float,
                 timeout: float = 10.0):
        self._generate, self._max_calls = generate, max_calls
        self._min_interval, self._timeout = min_interval, timeout
        self.calls, self._last = 0, 0.0

    async def explain(self, item: ExplainInput) -> tuple[str, str, bool]:
        """(title, explanation, written_by_model)."""
        fallback = template_text(item)
        if self.calls >= self._max_calls:
            return (*fallback, False)
        wait = self._last + self._min_interval - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        self.calls += 1
        self._last = time.monotonic()
        try:
            raw = await asyncio.wait_for(self._generate(prompt_for(item)), self._timeout)
        except Exception as exc:  # noqa: BLE001 - never block or fail the job on the model
            log.warning("explanation model call failed (%s); using the template",
                        type(exc).__name__)
            return (*fallback, False)
        checked = check_reply(raw, item)
        if checked is None:
            log.info("explanation reply rejected; using the template")
            return (*fallback, False)
        return (*checked, True)


def gemini_config():
    """JSON output in the reply shape. No thinking budget: current models refuse
    thinking_budget=0 (400 INVALID_ARGUMENT)."""
    from google.genai import types

    return types.GenerateContentConfig(
        response_mime_type="application/json", temperature=0.2, max_output_tokens=400,
        response_schema={"type": "object", "required": ["title", "explanation"],
                         "properties": {"title": {"type": "string"},
                                        "explanation": {"type": "string"}}})


def make_explainer(settings: Settings) -> ModelExplainer | None:
    """A Gemini-backed explainer, or None (templates only) without an API key."""
    if not settings.gemini_api_key:
        return None
    from google import genai

    client = genai.Client(api_key=settings.gemini_api_key)
    config = gemini_config()

    async def generate(prompt: str) -> str:
        response = await client.aio.models.generate_content(
            model=settings.gemini_model, contents=prompt, config=config)
        return response.text or ""

    return ModelExplainer(generate, max_calls=settings.gemini_max_calls_per_run,
                          min_interval=settings.gemini_min_interval_seconds,
                          timeout=settings.gemini_timeout_seconds)
