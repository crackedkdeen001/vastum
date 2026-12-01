"""BE-API-24…27 and GET /ai/jobs/{id}; BE-SYNC-02 recommendations; BE-VIEW-08."""
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import text

from tests.support.ai_helpers import build_history, by_type, recommendations, run_job
from tests.support.analytics_helpers import this_monday
from tests.support.factories import make_item
from tests.support.sync_helpers import pull_all


@pytest.fixture
async def history(client, admin_headers, db, facility):
    return await build_history(client, admin_headers, db, facility)


@pytest.fixture
async def analysed(db, facility, history):
    await run_job(db, facility)
    return history


# ---- POST /ai/run, GET /ai/jobs/{id} ------------------------------------------------

async def test_be_api_27_run_starts_a_background_job(client, admin_headers, app):
    # Act
    response = await client.post("/api/v1/ai/run", headers=admin_headers)

    # Assert
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "RUNNING"
    assert app.state.ai_runs == [uuid.UUID(body["job_id"])]


async def test_be_api_27_a_run_while_one_is_running_returns_the_same_job(client, admin_headers,
                                                                         app):
    # Arrange
    first = (await client.post("/api/v1/ai/run", headers=admin_headers)).json()

    # Act
    second = (await client.post("/api/v1/ai/run", headers=admin_headers)).json()

    # Assert
    assert second["job_id"] == first["job_id"]
    assert len(app.state.ai_runs) == 1  # not started twice


async def test_be_api_27_only_admins_can_run(client, logger_headers, viewer_headers):
    # Act
    by_logger = await client.post("/api/v1/ai/run", headers=logger_headers)
    by_viewer = await client.post("/api/v1/ai/run", headers=viewer_headers)

    # Assert
    assert by_logger.status_code == 403 and by_viewer.status_code == 403


async def test_ai_job_status_can_be_polled(client, admin_headers, viewer_headers, db,
                                           facility, history):
    # Arrange
    job = await run_job(db, facility)

    # Act
    response = await client.get(f"/api/v1/ai/jobs/{job.id}", headers=viewer_headers)

    # Assert
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "SUCCEEDED" and body["finished_at"]
    assert body["items_forecast"] == 3 and body["recommendations_created"] >= 5


async def test_ai_job_of_another_facility_is_not_found(client, other_admin_headers, db,
                                                       facility):
    # Arrange
    job = await run_job(db, facility)

    # Act
    response = await client.get(f"/api/v1/ai/jobs/{job.id}", headers=other_admin_headers)

    # Assert
    assert response.status_code == 404


# ---- GET /forecasts -----------------------------------------------------------------

async def test_be_api_24_forecast_with_the_last_12_weeks_of_usage(client, viewer_headers,
                                                                  analysed):
    # Act
    response = await client.get("/api/v1/forecasts",
                                params={"item_id": str(analysed.gloves.id)},
                                headers=viewer_headers)

    # Assert
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["item_id"] == str(analysed.gloves.id) and body["method"] == "EXP_SMOOTHING"
    assert [w["week_start"] for w in body["forecast"]] == [
        (this_monday() + timedelta(weeks=w)).isoformat() for w in range(8)]
    assert [w["week_start"] for w in body["actual"]] == [
        (this_monday() - timedelta(weeks=w)).isoformat() for w in range(12, 0, -1)]
    # weeks −12 and −11 come before the item's first event; week −10 is the delivery week
    assert [w["usage_qty"] for w in body["actual"]] == [0, 0, 0] + [10] * 9


async def test_be_api_24_item_without_a_forecast_returns_empty_forecast(client, admin_headers,
                                                                        db, facility):
    # Arrange
    item = await make_item(db, facility, "Unforecast")

    # Act
    body = (await client.get("/api/v1/forecasts", params={"item_id": str(item.id)},
                             headers=admin_headers)).json()

    # Assert
    assert body["forecast"] == [] and body["method"] is None
    assert len(body["actual"]) == 12


async def test_be_api_24_requires_an_item_of_this_facility(client, admin_headers,
                                                           other_admin_headers, analysed):
    # Act
    missing = await client.get("/api/v1/forecasts", headers=admin_headers)
    foreign = await client.get("/api/v1/forecasts", params={"item_id": str(analysed.gloves.id)},
                               headers=other_admin_headers)

    # Assert
    assert missing.status_code == 422
    assert foreign.status_code == 404


# ---- GET /recommendations, PATCH --------------------------------------------------

async def test_be_api_25_biggest_saving_first_with_names(client, logger_headers, analysed):
    # Act
    response = await client.get("/api/v1/recommendations", headers=logger_headers)

    # Assert
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    savings = [r["estimated_saving_kobo"] for r in data]
    with_saving = [s for s in savings if s is not None]
    assert with_saving == sorted(with_saving, reverse=True)
    assert savings[-1] is None  # REORDER has no saving and comes last
    spike = next(r for r in data if r["type"] == "WASTE_ANOMALY")
    assert spike["item_name"] == "Saline 500 ml" and spike["department_name"] == "Emergency"
    assert spike["status"] == "OPEN" and spike["evidence"]["waste_value_kobo"] == 1_000_000


async def test_be_api_25_filters_and_pages(client, admin_headers, analysed):
    # Act
    reorders = (await client.get("/api/v1/recommendations", params={"type": "REORDER"},
                                 headers=admin_headers)).json()["data"]
    page1 = (await client.get("/api/v1/recommendations", params={"limit": 2},
                              headers=admin_headers)).json()
    page2 = (await client.get("/api/v1/recommendations",
                              params={"limit": 2, "cursor": page1["next_cursor"]},
                              headers=admin_headers)).json()
    done = (await client.get("/api/v1/recommendations", params={"status": "DONE"},
                             headers=admin_headers)).json()["data"]

    # Assert
    assert {r["type"] for r in reorders} == {"REORDER"}
    assert len(page1["data"]) == 2 and page1["next_cursor"]
    assert not {r["id"] for r in page1["data"]} & {r["id"] for r in page2["data"]}
    assert done == []


async def test_be_api_26_admin_marks_a_recommendation_done(client, admin_headers, db, facility,
                                                           analysed):
    # Arrange
    [rec] = by_type(await recommendations(db, facility), "REORDER", analysed.gloves)

    # Act
    response = await client.patch(f"/api/v1/recommendations/{rec.id}",
                                  json={"status": "DONE"}, headers=admin_headers)

    # Assert
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "DONE" and body["resolved_at"]


@pytest.mark.parametrize("status", ["OPEN", "LATER", None])
async def test_be_api_26_status_must_be_done_or_dismissed(client, admin_headers, db, facility,
                                                          analysed, status):
    # Arrange
    rec = (await recommendations(db, facility))[0]

    # Act
    response = await client.patch(f"/api/v1/recommendations/{rec.id}",
                                  json={"status": status}, headers=admin_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_be_api_26_non_admins_and_other_facilities_cannot_update(
        client, logger_headers, other_admin_headers, db, facility, analysed):
    # Arrange
    rec = (await recommendations(db, facility))[0]
    url = f"/api/v1/recommendations/{rec.id}"

    # Act
    by_logger = await client.patch(url, json={"status": "DONE"}, headers=logger_headers)
    by_stranger = await client.patch(url, json={"status": "DONE"}, headers=other_admin_headers)

    # Assert
    assert by_logger.status_code == 403
    assert by_stranger.status_code == 404


# ---- sync and views -----------------------------------------------------------------

async def test_be_sync_02_last_page_carries_open_recommendations(client, admin_headers, db,
                                                                 facility, analysed):
    # Arrange
    recs = await recommendations(db, facility)
    done = recs[0]
    await client.patch(f"/api/v1/recommendations/{done.id}", json={"status": "DONE"},
                       headers=admin_headers)

    # Act
    pages, _ = await pull_all(client, admin_headers)

    # Assert
    sent = pages[-1]["recommendations"]
    assert {r["id"] for r in sent} == {str(r.id) for r in recs[1:]}
    assert all(r["status"] == "OPEN" and r["title"] for r in sent)


async def test_be_view_08_recommendations_view_has_names(db, facility, analysed):
    # Act
    rows = (await db.execute(text(
        "SELECT type, item_name, department_name, status FROM vw_recommendations "
        "WHERE facility_id = :f AND type = 'WASTE_ANOMALY'"), {"f": facility.id})).all()

    # Assert
    assert rows == [("WASTE_ANOMALY", "Saline 500 ml", "Emergency", "OPEN")]
