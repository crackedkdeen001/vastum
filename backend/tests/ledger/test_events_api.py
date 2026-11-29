"""BE-API-10/11/12: event endpoints, permissions, bulk, listing, immutability (BE-0)."""
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.models.event import StockEvent
from tests.support.ledger_helpers import ago, event, item_on_hand, post_event, post_ok, stock_in


async def test_be_auth_viewer_cannot_log_events(client, viewer_headers, drug):
    # Arrange
    payload = event("USAGE", drug, 1)

    # Act
    response = await post_event(client, viewer_headers, payload)

    # Assert
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


async def test_be_auth_logger_can_log_events(client, admin_headers, logger_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 5)

    # Act
    response = await post_event(client, logger_headers, event("USAGE", drug, 1))

    # Assert
    assert response.status_code == 201


async def test_be_api_10_event_records_caller_and_server_time(client, admin, admin_headers,
                                                              drug):
    # Arrange
    payload = event("STOCK_IN", drug, 5, batch_number="B", unit_cost_kobo=10,
                    expiry_date="2030-01-01", client_device_id="tablet-7", note="delivery")

    # Act
    stored = (await post_ok(client, admin_headers, payload))[0]

    # Assert
    assert stored["user_id"] == str(admin.id)
    assert stored["source"] == "MANUAL"
    assert stored["client_device_id"] == "tablet-7"
    assert stored["note"] == "delivery"
    assert datetime.fromisoformat(stored["recorded_at"]).tzinfo is not None


@pytest.mark.parametrize("which", ["unknown", "foreign"])
async def test_be_rule_05_unknown_or_foreign_item_is_422_and_not_stored(client, db,
                                                                        admin_headers,
                                                                        other_item, which):
    # Arrange
    item_id = str(uuid.uuid4()) if which == "unknown" else str(other_item.id)
    payload = {"id": str(uuid.uuid4()), "type": "USAGE", "item_id": item_id, "quantity": 1,
               "occurred_at": ago(minutes=1)}

    # Act
    response = await post_event(client, admin_headers, payload)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REFERENCE"
    assert await db.get(StockEvent, uuid.UUID(payload["id"])) is None


async def test_be0_occurred_at_without_timezone_is_rejected(client, admin_headers, drug):
    # Arrange
    payload = event("USAGE", drug, 1)
    payload["occurred_at"] = "2026-11-29T10:00:00"

    # Act
    response = await post_event(client, admin_headers, payload)

    # Assert
    assert response.status_code == 422


@pytest.mark.parametrize("bad", [{"type": "BORROW"}, {"waste_reason": "STOLEN"}])
async def test_be_api_10_unknown_enum_values_are_422(client, admin_headers, drug, bad):
    # Arrange
    payload = {**event("WASTE", drug, 1, waste_reason="LOST"), **bad}

    # Act
    response = await post_event(client, admin_headers, payload)

    # Assert
    assert response.status_code == 422


# ---- bulk (BE-API-11) ------------------------------------------------------

async def test_be_api_11_bulk_returns_results_in_input_order(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 5)
    events = [event("USAGE", drug, 2), event("USAGE", drug, 50), event("USAGE", drug, 1)]

    # Act
    response = await client.post("/api/v1/events/bulk", json={"events": events},
                                 headers=admin_headers)

    # Assert
    assert response.status_code == 200
    results = response.json()["results"]
    assert [r["id"] for r in results] == [e["id"] for e in events]
    assert [(r["status"], r["reject_reason"]) for r in results] == [
        ("ACCEPTED", None), ("REJECTED", "INSUFFICIENT_STOCK"), ("ACCEPTED", None)]
    assert await item_on_hand(client, admin_headers, drug) == 2


async def test_be_api_11_bulk_applies_events_in_occurred_at_order(client, admin_headers, drug):
    # Arrange: usage listed first but happened after the stock-in
    stock = event("STOCK_IN", drug, 5, batch_number="B", unit_cost_kobo=10,
                  expiry_date="2030-01-01")
    stock["occurred_at"] = ago(hours=2)
    usage = event("USAGE", drug, 3)
    usage["occurred_at"] = ago(hours=1)

    # Act
    response = await client.post("/api/v1/events/bulk", json={"events": [usage, stock]},
                                 headers=admin_headers)

    # Assert
    assert [r["status"] for r in response.json()["results"]] == ["ACCEPTED", "ACCEPTED"]


async def test_be_api_11_bulk_unknown_item_is_reported_without_blocking_others(
        client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 5)
    bad = {"id": str(uuid.uuid4()), "type": "USAGE", "item_id": str(uuid.uuid4()),
           "quantity": 1, "occurred_at": ago(minutes=2)}
    good = event("USAGE", drug, 1)

    # Act
    response = await client.post("/api/v1/events/bulk", json={"events": [bad, good]},
                                 headers=admin_headers)

    # Assert
    results = response.json()["results"]
    assert (results[0]["status"], results[0]["reject_reason"]) == ("REJECTED",
                                                                   "INVALID_REFERENCE")
    assert results[1]["status"] == "ACCEPTED"


async def test_be_api_11_bulk_is_capped_at_200(client, admin_headers, drug):
    # Arrange
    events = [event("USAGE", drug, 1) for _ in range(201)]

    # Act
    response = await client.post("/api/v1/events/bulk", json={"events": events},
                                 headers=admin_headers)

    # Assert
    assert response.status_code == 422


async def test_be_api_11_viewer_cannot_bulk(client, viewer_headers, drug):
    # Arrange / Act
    response = await client.post("/api/v1/events/bulk",
                                 json={"events": [event("USAGE", drug, 1)]},
                                 headers=viewer_headers)

    # Assert
    assert response.status_code == 403


# ---- listing (BE-API-12) ---------------------------------------------------

@pytest.fixture
async def history(client, admin_headers, logger_headers, drug, consumable, emergency):
    s1 = await stock_in(client, admin_headers, drug, 20, occurred_at=ago(days=3))
    s2 = await stock_in(client, admin_headers, consumable, 20, "GL", occurred_at=ago(days=3))
    u1 = (await post_ok(client, logger_headers, {**event("USAGE", drug, 2, department_id=emergency),
                                                 "occurred_at": ago(days=2)}))[0]
    w1 = (await post_ok(client, admin_headers, {**event("WASTE", consumable, 1,
                                                        waste_reason="DAMAGED"),
                                                "occurred_at": ago(days=1)}))[0]
    r1 = (await post_ok(client, admin_headers, event("USAGE", drug, 999)))[0]
    return {"s1": s1, "s2": s2, "u1": u1, "w1": w1, "r1": r1}


async def _ids(client, headers, query=""):
    response = await client.get(f"/api/v1/events{query}", headers=headers)
    assert response.status_code == 200, response.text
    return [e["id"] for e in response.json()["data"]]


async def test_be_api_12_lists_newest_first(client, viewer_headers, history):
    # Arrange
    h = history

    # Act
    ids = await _ids(client, viewer_headers)

    # Assert
    assert ids[:3] == [h["r1"]["id"], h["w1"]["id"], h["u1"]["id"]]
    assert set(ids[3:]) == {h["s1"]["id"], h["s2"]["id"]}


@pytest.mark.parametrize("query, expected", [
    ("?type=WASTE", ["w1"]),
    ("?status=REJECTED", ["r1"]),
    ("?type=USAGE&status=ACCEPTED", ["u1"]),
])
async def test_be_api_12_filters_by_type_and_status(client, admin_headers, history, query,
                                                    expected):
    # Arrange / Act
    ids = await _ids(client, admin_headers, query)

    # Assert
    assert ids == [history[k]["id"] for k in expected]


async def test_be_api_12_filters_by_item_department_and_user(client, admin_headers, history,
                                                             consumable, emergency,
                                                             logger_user):
    # Arrange / Act
    by_item = await _ids(client, admin_headers, f"?item_id={consumable.id}")
    by_dept = await _ids(client, admin_headers, f"?department_id={emergency.id}")
    by_user = await _ids(client, admin_headers, f"?user_id={logger_user.id}")

    # Assert
    assert by_item == [history["w1"]["id"], history["s2"]["id"]]
    assert by_dept == [history["u1"]["id"]]
    assert by_user == [history["u1"]["id"]]


async def test_be_api_12_filters_by_time_range(client, admin_headers, history):
    # Arrange
    start = (datetime.now(UTC) - timedelta(days=2, hours=12)).isoformat()
    end = (datetime.now(UTC) - timedelta(hours=12)).isoformat()

    # Act
    ids = await _ids(client, admin_headers, "?" + "&".join([
        f"from={start.replace('+', '%2B')}", f"to={end.replace('+', '%2B')}"]))

    # Assert
    assert ids == [history["w1"]["id"], history["u1"]["id"]]


async def test_be_api_12_paginates_with_cursor(client, admin_headers, history):
    # Arrange
    seen, cursor = [], None

    # Act
    while True:
        query = "?limit=2" + (f"&cursor={cursor}" if cursor else "")
        body = (await client.get(f"/api/v1/events{query}", headers=admin_headers)).json()
        seen += [e["id"] for e in body["data"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break

    # Assert
    assert seen == await _ids(client, admin_headers)
    assert len(seen) == 5


async def test_be0_tenancy_other_facility_events_are_invisible(client, other_admin_headers,
                                                               history):
    # Arrange / Act
    ids = await _ids(client, other_admin_headers)

    # Assert
    assert ids == []


# ---- immutability (BE-0) ---------------------------------------------------

@pytest.mark.parametrize("statement", [
    "UPDATE stock_event SET quantity = 99 WHERE id = :id",
    "DELETE FROM stock_event WHERE id = :id",
])
async def test_be0_stock_events_cannot_be_updated_or_deleted(client, db, admin_headers, drug,
                                                             statement):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 5)

    # Act / Assert
    with pytest.raises(DBAPIError, match="immutable"):
        async with db.begin_nested():
            await db.execute(text(statement), {"id": created["id"]})
    count = await db.scalar(select(func.count()).select_from(StockEvent))
    assert count == 1
