"""BE-AI-06: the language model only words the numbers; anything off falls back to a template."""
import asyncio
import json

import pytest

from app.core.config import Settings
from app.services.ai.explain import (
    ExplainInput,
    ModelExplainer,
    check_reply,
    make_explainer,
    prompt_for,
    template_text,
)

EXPIRY = ExplainInput(
    type="EXPIRY_RISK", item_name="Ceftriaxone 1 g", department_name=None,
    evidence={"at_risk_qty": 25, "at_risk_value_kobo": 1_100_000, "weekly_forecast": 7.0,
              "batches": [{"batch_number": "C-7", "expiry_date": "2024-12-25", "on_hand": 5,
                           "projected_use": 0, "at_risk_qty": 5,
                           "at_risk_value_kobo": 100_000, "expired": True}]})


def reply(title: str, explanation: str) -> str:
    return json.dumps({"title": title, "explanation": explanation})


class FakeModel:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts: list[str] = []

    async def __call__(self, prompt: str) -> str:
        self.prompts.append(prompt)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, BaseException):
            raise answer
        if callable(answer):
            return await answer()
        return answer


GOOD = reply("₦11,000 of Ceftriaxone 1 g may expire unused",
             "25 units will not be used before expiry, including batch C-7 which expired on "
             "2024-12-25 (₦1,000). Use them first or transfer them.")


async def test_be_ai_06_a_valid_reply_is_used():
    # Arrange
    explainer = ModelExplainer(FakeModel(GOOD), max_calls=20, min_interval=0)

    # Act
    title, explanation, by_model = await explainer.explain(EXPIRY)

    # Assert
    assert by_model is True
    assert title == "₦11,000 of Ceftriaxone 1 g may expire unused"
    assert explanation.startswith("25 units")


@pytest.mark.parametrize("bad", [
    "not json",
    json.dumps({"title": "Missing explanation"}),
    reply("x" * 81, "Fine."),
    reply("Fine", "x" * 301),
    reply("₦12,000 of Ceftriaxone 1 g may expire", "Invented amount."),  # not in evidence
    reply("Expiry risk", "About 40% of the stock will expire."),          # invented percent
])
async def test_be_ai_06_unusable_replies_fall_back_to_the_template(bad):
    # Arrange
    explainer = ModelExplainer(FakeModel(bad), max_calls=20, min_interval=0)

    # Act
    title, explanation, by_model = await explainer.explain(EXPIRY)

    # Assert
    assert by_model is False
    assert (title, explanation) == template_text(EXPIRY)


async def test_be_ai_06_model_errors_and_timeouts_fall_back_to_the_template():
    # Arrange
    async def slow():
        await asyncio.sleep(5)
        return GOOD

    explainer = ModelExplainer(FakeModel(RuntimeError("quota exceeded"), slow),
                               max_calls=20, min_interval=0, timeout=0.05)

    # Act
    first = await explainer.explain(EXPIRY)
    second = await explainer.explain(EXPIRY)

    # Assert
    assert first[2] is False and second[2] is False
    assert first[:2] == template_text(EXPIRY)


async def test_be_ai_06_calls_are_capped_per_run():
    # Arrange
    model = FakeModel(GOOD)
    explainer = ModelExplainer(model, max_calls=2, min_interval=0)

    # Act
    results = [await explainer.explain(EXPIRY) for _ in range(3)]

    # Assert
    assert [r[2] for r in results] == [True, True, False]
    assert len(model.prompts) == 2


def test_be_ai_06_no_api_key_means_no_model():
    # Arrange
    settings = Settings(gemini_api_key="")

    # Act
    explainer = make_explainer(settings)

    # Assert
    assert explainer is None


def test_be_ai_06_prompt_carries_the_evidence_and_the_rules():
    # Act
    prompt = prompt_for(EXPIRY)

    # Assert
    assert '"at_risk_value_kobo": 1100000' in prompt
    assert "₦11,000" in prompt  # pre-formatted naira so the model need not convert
    assert "Use only the numbers given" in prompt
    assert "medical advice" in prompt


@pytest.mark.parametrize("item", [
    ExplainInput("REORDER", "Syringe 5 ml", None,
                 {"on_hand": 20, "weekly_forecast": 10.0, "lead_time_days": 14,
                  "safety_stock": 6, "reorder_point": 26, "order_qty": 50, "pack_size": 10,
                  "weeks_of_cover": 2.0}),
    EXPIRY,
    ExplainInput("OVERSTOCK", "Gloves (box of 100)", None,
                 {"on_hand": 130, "weekly_forecast": 10.0, "weeks_of_cover": 13.0,
                  "keep_qty": 80, "excess_qty": 50, "excess_value_kobo": 80_000}),
    ExplainInput("OVERSTOCK", "Gloves", None,
                 {"on_hand": 40, "weekly_forecast": 0.0, "weeks_of_cover": None,
                  "keep_qty": 0, "excess_qty": 40, "excess_value_kobo": 40_000}),
    ExplainInput("WASTE_ANOMALY", "Ceftriaxone 1 g", "Emergency",
                 {"week_start": "2024-12-23", "waste_value_kobo": 1_400_000,
                  "previous_mean_kobo": 1_000_000, "previous_sd_kobo": 151_186,
                  "z_score": 2.65, "weeks_compared": 8}),
    ExplainInput("REORDER", "A" * 200, None,
                 {"on_hand": 0, "weekly_forecast": 1.0, "lead_time_days": 7,
                  "safety_stock": 0, "reorder_point": 1, "order_qty": 5, "pack_size": None,
                  "weeks_of_cover": 0.0}),
])
def test_be_ai_06_templates_fit_the_limits_and_pass_the_number_check(item):
    # Act
    title, explanation = template_text(item)

    # Assert
    assert 0 < len(title) <= 80 and 0 < len(explanation) <= 300
    assert check_reply(reply(title, explanation), item) == (title, explanation)


def test_regression_gemini_request_has_no_thinking_budget():
    # Bug (found on the first live call): current Gemini models refuse thinking_budget=0
    # with 400 INVALID_ARGUMENT, so every explanation fell back to the template.
    # Arrange
    from app.services.ai.explain import gemini_config

    # Act
    config = gemini_config()

    # Assert
    assert config.thinking_config is None
    assert config.response_mime_type == "application/json"
    assert set(config.response_schema["required"]) == {"title", "explanation"}
