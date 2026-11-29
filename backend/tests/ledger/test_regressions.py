"""Regression tests for bugs found while building Phase 2."""
from datetime import datetime, timedelta, timezone

from tests.support.factories import make_supplier
from tests.support.ledger_helpers import event, post_event, post_ok, stock_in


async def test_regression_timestamps_are_returned_in_utc_regardless_of_input_offset(
        client, admin_headers, drug):
    # Bug: fresh responses echoed the client's offset while replays used the DB session
    # time zone, so the same instant serialised differently and replays were not identical.
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    lagos_time = datetime.now(timezone(timedelta(hours=1))) - timedelta(minutes=5)
    payload = {**event("USAGE", drug, 1), "occurred_at": lagos_time.isoformat()}

    # Act
    fresh = (await post_event(client, admin_headers, payload)).json()["events"][0]
    replay = (await post_event(client, admin_headers, payload)).json()["events"][0]

    # Assert
    assert fresh == replay
    for key in ("occurred_at", "recorded_at"):
        assert datetime.fromisoformat(fresh[key]).utcoffset() == timedelta(0)
    assert datetime.fromisoformat(fresh["occurred_at"]) == lagos_time


async def test_regression_rejected_stock_in_with_foreign_supplier_is_stored(
        client, db, admin_headers, consumable, other_facility):
    # Bug: the rejection tried to clear a supplier_id field that stock_event does not have.
    # Arrange
    foreign = await make_supplier(db, other_facility, "Elsewhere Ltd")
    payload = event("STOCK_IN", consumable, 3, batch_number="X", unit_cost_kobo=1,
                    supplier_id=foreign)

    # Act
    response = await post_event(client, admin_headers, payload)

    # Assert
    assert response.status_code == 201
    assert response.json()["events"][0]["reject_reason"] == "INVALID_REFERENCE"


async def test_regression_catalogue_timestamps_are_utc(client, admin_headers):
    # Arrange / Act
    body = (await client.post("/api/v1/departments", json={"name": "Theatre"},
                              headers=admin_headers)).json()

    # Assert
    assert datetime.fromisoformat(body["created_at"]).utcoffset() == timedelta(0)


async def test_regression_split_replay_after_offset_input_is_identical(client, admin_headers,
                                                                      drug):
    # Arrange
    from tests.support.ledger_helpers import lagos_today
    await stock_in(client, admin_headers, drug, 1, "A", expiry=lagos_today() + timedelta(days=5))
    await stock_in(client, admin_headers, drug, 5, "B", expiry=lagos_today() + timedelta(days=50))
    offset_time = datetime.now(timezone(timedelta(hours=-5))) - timedelta(minutes=1)
    payload = {**event("USAGE", drug, 3), "occurred_at": offset_time.isoformat()}

    # Act
    fresh = await post_ok(client, admin_headers, payload)
    replay = (await post_event(client, admin_headers, payload)).json()["events"]

    # Assert
    assert fresh == replay
