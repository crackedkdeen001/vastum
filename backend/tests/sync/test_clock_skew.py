"""BE-SYNC-06: occurred_at more than 5 minutes in the future is replaced and flagged."""
from datetime import UTC, datetime, timedelta

from tests.support.ledger_helpers import event, post_ok, stock_in
from tests.support.sync_helpers import pull_all, push_ok


def _future(minutes: int) -> str:
    return (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat()


async def _stored(client, headers, event_id):
    pages, _ = await pull_all(client, headers)
    return next(e for p in pages for e in p["stock_events"] if e["id"] == event_id)


async def test_be_sync_06_far_future_occurred_at_is_replaced_and_flagged(client, admin_headers,
                                                                         drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 5)
    skewed = {**event("USAGE", drug, 1), "occurred_at": _future(60)}

    # Act
    await push_ok(client, admin_headers, [skewed])

    # Assert
    stored = await _stored(client, admin_headers, skewed["id"])
    assert stored["clock_skew"] is True
    occurred = datetime.fromisoformat(stored["occurred_at"])
    assert abs(occurred - datetime.now(UTC)) < timedelta(minutes=1)
    assert stored["occurred_at"] == stored["recorded_at"]


async def test_be_sync_06_small_drift_is_left_alone(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 5)
    near = {**event("USAGE", drug, 1), "occurred_at": _future(4)}

    # Act
    stored = (await post_ok(client, admin_headers, near))[0]

    # Assert
    assert stored["clock_skew"] is False
    assert datetime.fromisoformat(stored["occurred_at"]) == datetime.fromisoformat(
        near["occurred_at"])


async def test_be_sync_06_applies_to_the_events_api_too(client, admin_headers, drug):
    # Arrange
    payload = {**event("STOCK_IN", drug, 5, batch_number="F", unit_cost_kobo=1,
                       expiry_date="2030-01-01"), "occurred_at": _future(30)}

    # Act
    stored = (await post_ok(client, admin_headers, payload))[0]

    # Assert
    assert stored["clock_skew"] is True


async def test_be_sync_06_normal_events_are_not_flagged(client, admin_headers, drug):
    # Arrange / Act
    created = await stock_in(client, admin_headers, drug, 5)

    # Assert
    assert created["clock_skew"] is False
