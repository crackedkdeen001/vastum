"""BE-RULE-06 / BE-AC-01: posting the same event id twice creates exactly one event."""
from datetime import timedelta

from sqlalchemy import func, select

from app.models.event import StockEvent
from tests.support.ledger_helpers import event, item_on_hand, lagos_today, post_event, stock_in


async def _count_events(db) -> int:
    return await db.scalar(select(func.count()).select_from(StockEvent))


async def test_be_ac_01_same_event_twice_creates_one_event(client, db, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    payload = event("USAGE", drug, 3)
    first = await post_event(client, admin_headers, payload)
    before = await _count_events(db)

    # Act
    second = await post_event(client, admin_headers, payload)

    # Assert
    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json() == first.json()
    assert await _count_events(db) == before
    assert await item_on_hand(client, admin_headers, drug) == 7


async def test_be_rule_06_replay_returns_stored_result_even_if_payload_differs(
        client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    payload = event("USAGE", drug, 3)
    first = (await post_event(client, admin_headers, payload)).json()

    # Act
    replay = await post_event(client, admin_headers, {**payload, "quantity": 9})

    # Assert
    assert replay.json() == first
    assert await item_on_hand(client, admin_headers, drug) == 7


async def test_be_rule_06_replay_of_split_event_returns_all_parts(client, db, admin_headers,
                                                                  drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 2, "A", expiry=lagos_today() + timedelta(days=10))
    await stock_in(client, admin_headers, drug, 5, "B", expiry=lagos_today() + timedelta(days=99))
    payload = event("USAGE", drug, 4)
    first = (await post_event(client, admin_headers, payload)).json()
    before = await _count_events(db)

    # Act
    replay = await post_event(client, admin_headers, payload)

    # Assert
    assert len(first["events"]) == 2
    assert replay.json() == first
    assert await _count_events(db) == before


async def test_be_rule_06_replay_of_rejected_event_returns_the_rejection(client, admin_headers,
                                                                         drug):
    # Arrange
    payload = event("USAGE", drug, 3)  # nothing in stock
    first = (await post_event(client, admin_headers, payload)).json()
    await stock_in(client, admin_headers, drug, 10)

    # Act
    replay = await post_event(client, admin_headers, payload)

    # Assert
    assert replay.status_code == 200
    assert replay.json()["events"][0]["reject_reason"] == "INSUFFICIENT_STOCK"
    assert replay.json() == first
