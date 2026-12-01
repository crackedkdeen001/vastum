"""The BE-AI job for one facility: forecast every active item, apply the rules, keep one
OPEN recommendation per (type, item, department), then word new or changed ones.

Runs nightly (02:00 Lagos, every facility), from `POST /ai/run` in the background, and from
`python -m app.jobs ai-run`. Each run is recorded in `ai_job` (gap G4).
"""
import json
import logging
import uuid
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import BackgroundTasks
from sqlalchemy import delete, insert, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.ai import AiJob, Forecast, Recommendation
from app.models.catalogue import Department, Item
from app.models.facility import Facility
from app.services.ai.explain import ExplainInput, ModelExplainer, make_explainer, template_text
from app.services.ai.forecast import forecast
from app.services.ai.rules import (
    ANOMALY_WEEKS,
    BatchStock,
    Finding,
    expiry_risk,
    in_date,
    overstock,
    reorder,
    waste_anomaly,
    weekly_use,
)

log = logging.getLogger("app.ai.job")

LAGOS = ZoneInfo("Africa/Lagos")
STALE_JOB = timedelta(hours=1)
COOLDOWN = timedelta(days=7)  # decision 4: after DONE or DISMISSED
FAILED_MESSAGE = "The analysis stopped unexpectedly"
_FROM_SETTINGS = object()

Key = tuple[str, uuid.UUID | None, uuid.UUID | None]


# ---- claiming a run ---------------------------------------------------------------------

async def claim_job(db: AsyncSession, facility_id: uuid.UUID, trigger: str,
                    user_id: uuid.UUID | None, now: datetime | None = None
                    ) -> tuple[AiJob, bool]:
    """(job, started). A run already in progress for the facility is returned instead."""
    now = now or datetime.now(UTC)
    await db.execute(update(AiJob).where(
        AiJob.facility_id == facility_id, AiJob.status == "RUNNING",
        AiJob.started_at < now - STALE_JOB).values(
        status="FAILED", finished_at=now, error=FAILED_MESSAGE))
    running = select(AiJob).where(AiJob.facility_id == facility_id, AiJob.status == "RUNNING")
    if (existing := await db.scalar(running)) is not None:
        await db.commit()
        return existing, False
    job = AiJob(facility_id=facility_id, trigger=trigger, status="RUNNING", started_by=user_id,
                started_at=now)
    try:
        async with db.begin_nested():
            db.add(job)
            await db.flush()
    except IntegrityError:  # uq_ai_job_running: another request got there first
        existing = await db.scalar(running)
        await db.commit()
        return existing, False
    await db.commit()
    return job, True


async def start_job(db: AsyncSession, facility_id: uuid.UUID, trigger: str,
                    user_id: uuid.UUID | None, now: datetime | None = None) -> AiJob:
    return (await claim_job(db, facility_id, trigger, user_id, now))[0]


# ---- reading the facility's data ----------------------------------------------------------

def _week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


async def _usage_series(db, facility_id, this_week: date) -> dict[uuid.UUID, list[int]]:
    rows = await db.execute(text(
        "SELECT item_id, usage_qty FROM vw_usage_weekly "
        "WHERE facility_id = :f AND week_start < :w ORDER BY item_id, week_start"),
        {"f": facility_id, "w": this_week})
    series: dict[uuid.UUID, list[int]] = defaultdict(list)
    for item_id, qty in rows:
        series[item_id].append(int(qty))
    return series


async def _batches(db, facility_id, cutoff: datetime) -> dict[uuid.UUID, list[BatchStock]]:
    """On-hand per batch as of `cutoff`, summed like vw_stock_on_hand (BE-RULE-01)."""
    rows = await db.execute(text(
        "SELECT b.id, b.item_id, b.batch_number, b.expiry_date, b.received_at, "
        "       b.unit_cost_kobo, SUM(e.signed_qty) AS on_hand "
        "FROM batch b JOIN ledger_effective_event e ON e.batch_id = b.id "
        "WHERE b.facility_id = :f AND e.occurred_at < :cutoff "
        "GROUP BY b.id HAVING SUM(e.signed_qty) > 0"),
        {"f": facility_id, "cutoff": cutoff})
    found: dict[uuid.UUID, list[BatchStock]] = defaultdict(list)
    for batch_id, item_id, number, expiry, received, cost, on_hand in rows:
        found[item_id].append(BatchStock(batch_id, number, expiry, received, int(on_hand),
                                         int(cost)))
    return found


async def _weekly_waste(db, facility_id, this_week: date) -> dict[tuple, dict[date, int]]:
    """Waste value per (item, department) per week, for the last ANOMALY_WEEKS + 1 weeks."""
    rows = await db.execute(text(
        "SELECT item_id, department_id, date_trunc('week', lagos_date)::date AS week, "
        "       SUM(value_kobo) FROM vw_waste_detail "
        "WHERE facility_id = :f AND lagos_date >= :start AND lagos_date < :end "
        "GROUP BY 1, 2, 3"),
        {"f": facility_id, "start": this_week - timedelta(weeks=ANOMALY_WEEKS + 1),
         "end": this_week})
    found: dict[tuple, dict[date, int]] = defaultdict(dict)
    for item_id, department_id, week, value in rows:
        found[(item_id, department_id)][week] = int(value or 0)
    return found


# ---- the run ------------------------------------------------------------------------------

def _normalised(evidence: dict) -> dict:
    return json.loads(json.dumps(evidence))


def explain_input(rec: Recommendation, items: dict, departments: dict) -> ExplainInput:
    return ExplainInput(rec.type, items.get(rec.item_id), departments.get(rec.department_id),
                        rec.evidence)


async def _analyse(db: AsyncSession, job: AiJob, as_of: date, now: datetime, method: str
                   ) -> list[tuple[Recommendation, ExplainInput]]:
    facility_id = job.facility_id
    this_week = _week_start(as_of)
    next_day = datetime.combine(as_of + timedelta(days=1), time(), LAGOS).astimezone(UTC)
    cutoff = min(now, next_day)

    items = list(await db.scalars(select(Item).where(
        Item.facility_id == facility_id, Item.is_active.is_(True))))
    names = {i.id: i.name for i in items}
    departments = dict((await db.execute(select(Department.id, Department.name).where(
        Department.facility_id == facility_id))).all())
    series = await _usage_series(db, facility_id, this_week)
    batches = await _batches(db, facility_id, cutoff)

    # BE-AI-01: forecasts, replacing the previous run.
    await db.execute(delete(Forecast).where(Forecast.facility_id == facility_id))
    candidates: list[tuple[Key, Finding]] = []
    forecast_rows = []
    for item in items:
        history = series.get(item.id, [])
        result = forecast(history, method)
        if result is None:
            continue
        job.items_forecast += 1
        forecast_rows += [{"facility_id": facility_id, "item_id": item.id,
                           "week_start": this_week + timedelta(weeks=w), "forecast_qty": v,
                           "method": result.method, "generated_at": now}
                          for w, v in enumerate(result.values)]
        f: Decimal = weekly_use(result.values)
        stock = batches.get(item.id, [])
        on_hand = sum(b.on_hand for b in in_date(stock, as_of))
        found = {
            "REORDER": reorder(weekly_forecast=f, recent_usage=history,
                               history_weeks=len(history), on_hand=on_hand,
                               lead_time_days=item.lead_time_days, pack_size=item.pack_size),
            "EXPIRY_RISK": expiry_risk(stock, f, as_of),
            "OVERSTOCK": overstock(stock, f, history_weeks=len(history), as_of=as_of),
        }
        candidates += [((type_, item.id, None), finding)
                       for type_, finding in found.items() if finding]
    if forecast_rows:
        await db.execute(insert(Forecast), forecast_rows)

    # BE-AI-05: the last complete week against the 8 before it, per item × department.
    last_week = this_week - timedelta(weeks=1)
    for (item_id, department_id), weeks in (await _weekly_waste(db, facility_id,
                                                                this_week)).items():
        if item_id not in names or last_week not in weeks:
            continue
        previous = [weeks.get(last_week - timedelta(weeks=k), 0)
                    for k in range(ANOMALY_WEEKS, 0, -1)]
        finding = waste_anomaly(weeks[last_week], previous, week_start=last_week)
        if finding:
            candidates.append((("WASTE_ANOMALY", item_id, department_id), finding))

    # BE-AI-07 de-duplication and the decision 4 cooldown.
    recs = list(await db.scalars(select(Recommendation).where(
        Recommendation.facility_id == facility_id,
        (Recommendation.status == "OPEN") | (Recommendation.resolved_at >= now - COOLDOWN))))
    open_by_key = {(r.type, r.item_id, r.department_id): r for r in recs if r.status == "OPEN"}
    cooling = {(r.type, r.item_id, r.department_id) for r in recs if r.status != "OPEN"}

    to_explain: list[tuple[Recommendation, ExplainInput]] = []
    for key, finding in candidates:
        evidence = _normalised(finding.evidence)
        rec = open_by_key.get(key)
        if rec is not None:
            job.recommendations_updated += 1
            rec.generated_at = now
            if rec.evidence == evidence:
                continue
            rec.evidence, rec.estimated_saving_kobo = evidence, finding.saving_kobo
        elif key in cooling:
            continue
        else:
            job.recommendations_created += 1
            rec = Recommendation(facility_id=facility_id, type=key[0], item_id=key[1],
                                 department_id=key[2], evidence=evidence,
                                 estimated_saving_kobo=finding.saving_kobo, status="OPEN",
                                 generated_at=now)
            db.add(rec)
        source = explain_input(rec, names, departments)
        rec.title, rec.explanation = template_text(source)
        to_explain.append((rec, source))
    await db.flush()
    return to_explain


async def perform_job(db: AsyncSession, job_id: uuid.UUID, *,
                      explainer: ModelExplainer | None | object = _FROM_SETTINGS,
                      as_of: date | None = None, now: datetime | None = None) -> AiJob:
    """Run a claimed job to the end. `explainer=None` means templates only."""
    settings = get_settings()
    now = now or datetime.now(UTC)
    as_of = as_of or settings.ai_as_of_date or now.astimezone(LAGOS).date()
    if explainer is _FROM_SETTINGS:
        explainer = make_explainer(settings)
    job = await db.get(AiJob, job_id)
    job.as_of = as_of
    try:
        to_explain = await _analyse(db, job, as_of, now, settings.ai_forecast_method)
        await db.commit()
    except Exception:
        log.exception("AI job %s failed", job_id)
        await db.rollback()
        job = await db.get(AiJob, job_id, populate_existing=True)
        job.status, job.finished_at, job.error = "FAILED", datetime.now(UTC), FAILED_MESSAGE
        await db.commit()
        return job

    # BE-AI-06: biggest saving first, so the call cap is spent where it matters most.
    if explainer is not None:
        to_explain.sort(key=lambda entry: entry[0].estimated_saving_kobo or -1, reverse=True)
        for rec, source in to_explain:
            title, explanation, by_model = await explainer.explain(source)
            if by_model:
                rec.title, rec.explanation = title, explanation
                job.explained_by_model += 1
    job.status, job.finished_at = "SUCCEEDED", datetime.now(UTC)
    await db.commit()
    log.info("AI job %s: items=%d created=%d updated=%d by_model=%d", job_id,
             job.items_forecast, job.recommendations_created, job.recommendations_updated,
             job.explained_by_model)
    return job


# ---- schedule and background ------------------------------------------------------------

async def run_ai_all_facilities(as_of: date | None = None) -> None:
    """Nightly / CLI entry point: one run per facility, one after another."""
    try:
        async with SessionLocal() as db:
            facility_ids = list(await db.scalars(select(Facility.id).order_by(Facility.id)))
        for facility_id in facility_ids:
            async with SessionLocal() as db:
                job, started = await claim_job(db, facility_id, "SCHEDULED", None)
                if started:
                    await perform_job(db, job.id, as_of=as_of)
    except Exception:
        log.exception("scheduled AI run failed")


async def _run_in_background(job_id: uuid.UUID) -> None:
    try:
        async with SessionLocal() as db:
            await perform_job(db, job_id)
    except Exception:
        log.exception("background AI job %s crashed", job_id)


def get_ai_trigger(background_tasks: BackgroundTasks) -> Callable[[uuid.UUID], None]:
    def trigger(job_id: uuid.UUID) -> None:
        background_tasks.add_task(_run_in_background, job_id)
    return trigger
