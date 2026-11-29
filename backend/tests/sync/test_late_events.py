"""BE-RULE-07: late events are validated as of occurred_at; conflicts raise one alert."""
from sqlalchemy import select

from app.models.alert import Alert
from tests.support.ledger_helpers import ago, batch_on_hand, event, post_ok, stock_in
from tests.support.sync_helpers import make_conflict, push_ok


async def _alerts(db, item):
    return list(await db.scalars(select(Alert).where(Alert.item_id == item.id)))


async def test_be_rule_07_late_event_valid_at_its_time_is_accepted_and_flags_conflict(
        client, db, admin_headers, drug):
    # Arrange / Act
    result = await make_conflict(client, admin_headers, drug)

    # Assert
    assert result["status"] == "ACCEPTED"
    assert await batch_on_hand(client, admin_headers, drug) == {}  # -3: no stock to list
    alerts = await _alerts(db, drug)
    assert [(a.type, a.is_read) for a in alerts] == [("STOCK_CONFLICT", False)]
    assert drug.name in alerts[0].message


async def test_be_rule_07_late_event_that_keeps_stock_positive_raises_no_alert(client, db,
                                                                               admin_headers,
                                                                               drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 20, occurred_at=ago(days=2))
    await post_ok(client, admin_headers, {**event("USAGE", drug, 6), "occurred_at": ago(hours=1)})

    # Act
    late = await push_ok(client, admin_headers,
                         [{**event("USAGE", drug, 5), "occurred_at": ago(days=1)}])

    # Assert
    assert late[0]["status"] == "ACCEPTED"
    assert await _alerts(db, drug) == []


async def test_be_rule_07_late_event_invalid_at_its_own_time_is_rejected(client, admin_headers,
                                                                         drug):
    # Arrange: stock only arrived two days ago
    await stock_in(client, admin_headers, drug, 50, occurred_at=ago(days=2))

    # Act
    late = await push_ok(client, admin_headers,
                         [{**event("USAGE", drug, 1), "occurred_at": ago(days=3)}])

    # Assert
    assert late[0]["reject_reason"] == "INSUFFICIENT_STOCK"


async def test_be_rule_07_batch_received_later_cannot_be_named_either(client, admin_headers,
                                                                      drug):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 50, occurred_at=ago(days=2))

    # Act
    late = await push_ok(client, admin_headers, [{
        **event("USAGE", drug, 1, batch_id=created["batch_id"]), "occurred_at": ago(days=3)}])

    # Assert
    assert late[0]["reject_reason"] == "INSUFFICIENT_STOCK"


async def test_be_rule_07_only_one_unread_conflict_alert_per_item(client, db, admin_headers,
                                                                  drug):
    # Arrange
    await make_conflict(client, admin_headers, drug)

    # Act: a second late usage deepens the same conflict
    await push_ok(client, admin_headers,
                  [{**event("USAGE", drug, 1), "occurred_at": ago(hours=30)}])

    # Assert
    assert len(await _alerts(db, drug)) == 1


async def test_be_rule_07_new_conflict_after_alert_is_read_creates_a_new_alert(client, db,
                                                                               admin_headers,
                                                                               drug):
    # Arrange
    await make_conflict(client, admin_headers, drug)
    alert = (await _alerts(db, drug))[0]
    await client.patch(f"/api/v1/alerts/{alert.id}", json={"is_read": True},
                       headers=admin_headers)

    # Act
    await push_ok(client, admin_headers,
                  [{**event("USAGE", drug, 1), "occurred_at": ago(hours=30)}])

    # Assert
    alerts = await _alerts(db, drug)
    assert sorted(a.is_read for a in alerts) == [False, True]


async def test_be_rule_07_late_count_uses_on_hand_as_of_its_time(client, admin_headers, drug):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 10, occurred_at=ago(days=2))
    await post_ok(client, admin_headers, {**event("USAGE", drug, 4), "occurred_at": ago(hours=1)})

    # Act: counted 10 yesterday, which matched the shelf then
    late = await push_ok(client, admin_headers, [{
        **event("COUNT_ADJUST", drug, 10, batch_id=created["batch_id"]),
        "occurred_at": ago(days=1)}])

    # Assert
    assert late[0]["status"] == "ACCEPTED"
    assert await batch_on_hand(client, admin_headers, drug) == {"B1": 6}
