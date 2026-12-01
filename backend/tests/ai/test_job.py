"""BE-AI job: forecasts and recommendations written per facility (BE-AI-01…07, G4, BE-AC-06)."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text, update

from app.models.ai import AiJob, Forecast, Recommendation
from app.services.ai import job as job_module
from app.services.ai.explain import ModelExplainer
from app.services.ai.job import perform_job, start_job
from tests.ai.test_explain import FakeModel, reply
from tests.support.ai_helpers import build_history, by_type, recommendations, run_job
from tests.support.analytics_helpers import this_monday
from tests.support.factories import make_item


@pytest.fixture
async def history(client, admin_headers, db, facility):
    return await build_history(client, admin_headers, db, facility)


async def test_be_ac_06_a_small_history_gives_at_least_five_recommendations(db, facility,
                                                                            history):
    # Act
    job = await run_job(db, facility)

    # Assert
    recs = await recommendations(db, facility)
    types = {r.type for r in recs}
    assert job.status == "SUCCEEDED"
    assert len(recs) >= 5
    assert {"EXPIRY_RISK", "REORDER", "WASTE_ANOMALY"} <= types
    assert all(r.title and r.explanation and r.evidence for r in recs)


async def test_be_ai_rules_fire_with_the_expected_numbers(db, facility, history):
    # Act
    await run_job(db, facility)

    # Assert
    recs = await recommendations(db, facility)
    [reorder] = by_type(recs, "REORDER", history.gloves)
    # weekly usage [0 (delivery week), 10 × 9]: sd 3.162 → safety ⌈1.65 × 3.162 × √2⌉ = 8,
    # reorder point ⌈10 × 2 + 8⌉ = 28 ≥ 10 on hand; order 10 × 6 + 8 − 10 = 58 → packs → 60
    assert reorder.evidence["safety_stock"] == 8 and reorder.evidence["reorder_point"] == 28
    assert reorder.evidence["order_qty"] == 60 and reorder.evidence["on_hand"] == 10
    assert reorder.department_id is None and reorder.estimated_saving_kobo is None
    [expiry] = by_type(recs, "EXPIRY_RISK", history.ceftriaxone)
    assert expiry.evidence["at_risk_qty"] == 137 - 20
    assert expiry.estimated_saving_kobo == 117 * 50_000
    [overstock] = by_type(recs, "OVERSTOCK", history.ceftriaxone)
    assert overstock.evidence["on_hand"] == 137
    [spike] = by_type(recs, "WASTE_ANOMALY", history.saline)
    assert spike.department_id == history.emergency.id
    assert spike.estimated_saving_kobo == 1_000_000
    assert spike.evidence["week_start"] == (this_monday() - timedelta(weeks=1)).isoformat()


async def test_be_ai_01_forecasts_cover_the_next_8_weeks_from_this_week(db, facility, history):
    # Act
    await run_job(db, facility)

    # Assert
    rows = list(await db.scalars(select(Forecast).where(
        Forecast.item_id == history.gloves.id).order_by(Forecast.week_start)))
    assert [r.week_start for r in rows] == [this_monday() + timedelta(weeks=w)
                                            for w in range(8)]
    assert {r.method for r in rows} == {"EXP_SMOOTHING"}  # 10 complete weeks of history
    assert float(rows[0].forecast_qty) == pytest.approx(10, abs=0.1)


async def test_be_ai_01_a_new_item_without_complete_weeks_gets_no_forecast(db, facility,
                                                                           history):
    # Arrange
    new_item = await make_item(db, facility, "Brand new item")

    # Act
    await run_job(db, facility)

    # Assert
    count = await db.scalar(select(Forecast.id).where(Forecast.item_id == new_item.id))
    assert count is None


async def test_be_ai_07_a_second_run_updates_open_recommendations_instead_of_adding(
        db, facility, history):
    # Arrange
    await run_job(db, facility)
    first = {(r.type, r.item_id, r.department_id): r.id for r in await recommendations(db, facility)}

    # Act
    second_job = await run_job(db, facility)

    # Assert
    second = {(r.type, r.item_id, r.department_id): r.id
              for r in await recommendations(db, facility)}
    assert second == first
    assert second_job.recommendations_created == 0
    assert second_job.recommendations_updated == len(first)
    forecasts = await db.scalar(text("SELECT count(*) FROM forecast WHERE item_id = :i"),
                                {"i": history.gloves.id})
    assert forecasts == 8  # replaced, not appended


async def test_be_ai_07_a_dismissed_recommendation_stays_away_for_7_days(db, facility, history):
    # Arrange
    await run_job(db, facility)
    [reorder] = by_type(await recommendations(db, facility), "REORDER", history.gloves)
    reorder.status, reorder.resolved_at = "DISMISSED", datetime.now(UTC)
    await db.commit()

    # Act
    await run_job(db, facility)

    # Assert
    assert by_type(await recommendations(db, facility), "REORDER", history.gloves) == []


async def test_be_ai_07_after_the_cooldown_the_recommendation_can_return(db, facility, history):
    # Arrange
    await run_job(db, facility)
    [reorder] = by_type(await recommendations(db, facility), "REORDER", history.gloves)
    reorder.status = "DONE"
    reorder.resolved_at = datetime.now(UTC) - timedelta(days=8)
    await db.commit()

    # Act
    await run_job(db, facility)

    # Assert
    [again] = by_type(await recommendations(db, facility), "REORDER", history.gloves)
    assert again.id != reorder.id


async def test_be_ai_job_never_touches_another_facility(db, facility, other_facility, history):
    # Arrange
    await run_job(db, other_facility)

    # Act
    other = await recommendations(db, other_facility, status=None)

    # Assert
    assert other == []
    assert await recommendations(db, facility, status=None) == []


async def test_g4_the_job_record_has_status_and_counts(db, facility, history, admin):
    # Act
    job = await run_job(db, facility, user=admin)

    # Assert
    stored = await db.get(AiJob, job.id, populate_existing=True)
    assert stored.status == "SUCCEEDED" and stored.finished_at is not None
    assert stored.started_by == admin.id and stored.trigger == "MANUAL"
    assert stored.items_forecast == 3
    assert stored.recommendations_created == len(await recommendations(db, facility))
    assert stored.explained_by_model == 0


async def test_g4_a_second_start_while_running_returns_the_running_job(db, facility):
    # Arrange
    first = await start_job(db, facility.id, "MANUAL", None)

    # Act
    second = await start_job(db, facility.id, "SCHEDULED", None)

    # Assert
    assert second.id == first.id and second.status == "RUNNING"


async def test_g4_a_job_left_running_by_a_crash_is_closed_after_an_hour(db, facility):
    # Arrange
    stale = await start_job(db, facility.id, "MANUAL", None)
    await db.execute(update(AiJob).where(AiJob.id == stale.id).values(
        started_at=datetime.now(UTC) - timedelta(hours=2)))
    await db.commit()

    # Act
    fresh = await start_job(db, facility.id, "MANUAL", None)

    # Assert
    closed = await db.get(AiJob, stale.id, populate_existing=True)
    assert fresh.id != stale.id
    assert closed.status == "FAILED" and closed.error


async def test_g4_a_failure_is_recorded_on_the_job(db, facility, history, monkeypatch):
    # Arrange
    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(job_module, "forecast", broken)
    job = await start_job(db, facility.id, "MANUAL", None)
    facility_ref = SimpleNamespace(id=facility.id)  # the rollback expires loaded objects

    # Act
    result = await perform_job(db, job.id)

    # Assert
    assert result.status == "FAILED"
    assert result.error == "The analysis stopped unexpectedly"  # no internals leaked
    assert await recommendations(db, facility_ref, status=None) == []


async def test_be_ai_03_job_numbers_match_the_expiry_risk_view(db, facility, history):
    # Act
    await run_job(db, facility)

    # Assert: BE-AC-05 spirit - the AI and the analyst's view agree
    [expiry] = by_type(await recommendations(db, facility), "EXPIRY_RISK", history.ceftriaxone)
    view_total = await db.scalar(text(
        "SELECT SUM(at_risk_value_kobo) FROM vw_expiry_risk WHERE item_id = :i"),
        {"i": history.ceftriaxone.id})
    assert expiry.estimated_saving_kobo == view_total
    method = await db.scalar(text(
        "SELECT method FROM vw_weekly_use_projection WHERE item_id = :i"),
        {"i": history.ceftriaxone.id})
    assert method == "EXP_SMOOTHING"  # BE-VIEW-10 now reads the forecast


async def test_be_ai_as_of_date_runs_the_analysis_for_an_earlier_week(db, facility, history):
    # Arrange: as of 3 weeks ago, the waste spike (last week) has not happened yet
    as_of = this_monday() - timedelta(weeks=3) + timedelta(days=2)

    # Act
    await run_job(db, facility, as_of=as_of)

    # Assert
    first_week = await db.scalar(select(Forecast.week_start).where(
        Forecast.item_id == history.gloves.id).order_by(Forecast.week_start).limit(1))
    assert first_week == this_monday() - timedelta(weeks=3)
    assert by_type(await recommendations(db, facility), "WASTE_ANOMALY") == []


async def test_be_ai_06_explanations_come_from_the_model_only_when_evidence_changes(
        db, facility, history):
    # Arrange: a model that just repeats the template, so its reply always passes the check
    calls: list[str] = []

    async def echo(prompt: str) -> str:
        calls.append(prompt)
        return reply("Model title", "Model explanation.")

    explainer = ModelExplainer(echo, max_calls=50, min_interval=0)
    await run_job(db, facility, explainer=explainer)
    first_calls = len(calls)

    # Act
    await run_job(db, facility, explainer=ModelExplainer(echo, max_calls=50, min_interval=0))

    # Assert
    recs = await recommendations(db, facility)
    assert first_calls == len(recs)
    assert len(calls) == first_calls  # nothing changed, so no new calls
    assert {r.title for r in recs} == {"Model title"}


async def test_be_ai_06_biggest_savings_are_explained_first_within_the_cap(db, facility,
                                                                           history):
    # Arrange
    model = FakeModel(reply("Model title", "Model explanation."))
    explainer = ModelExplainer(model, max_calls=1, min_interval=0)

    # Act
    job = await run_job(db, facility, explainer=explainer)

    # Assert
    recs = await recommendations(db, facility)
    top = max(recs, key=lambda r: r.estimated_saving_kobo or -1)
    assert top.title == "Model title"
    others = [r for r in recs if r.id != top.id]
    assert all(r.title != "Model title" for r in others)
    assert job.explained_by_model == 1
    assert all(r.title and r.explanation for r in others)  # template text


async def test_be_ai_open_recommendation_unique_per_type_item_department(db, facility, history):
    # Arrange
    await run_job(db, facility)
    [spike] = by_type(await recommendations(db, facility), "WASTE_ANOMALY", history.saline)

    # Act / Assert: the database refuses a second OPEN copy
    db.add(Recommendation(facility_id=facility.id, type=spike.type, item_id=spike.item_id,
                          department_id=spike.department_id, title="dup", explanation="dup",
                          evidence={}, status="OPEN", generated_at=datetime.now(UTC)))
    with pytest.raises(Exception, match="uq_recommendation_open"):
        await db.flush()
