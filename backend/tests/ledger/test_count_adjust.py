"""COUNT_ADJUST: BE-RULE-02 (batch-level, item-level, zero difference)."""
import logging
from datetime import timedelta

from tests.support.ledger_helpers import (
    ago,
    batch_on_hand,
    event,
    item_on_hand,
    lagos_today,
    post_ok,
    stock_in,
)

SOON = lagos_today() + timedelta(days=30)
LATER = lagos_today() + timedelta(days=300)


async def test_be_rule_02_batch_count_below_on_hand_stores_negative_difference(
        client, admin_headers, drug):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 10)

    # Act
    events = await post_ok(client, admin_headers,
                           event("COUNT_ADJUST", drug, 7, batch_id=created["batch_id"]))

    # Assert
    assert (events[0]["quantity"], events[0]["delta_sign"]) == (3, -1)
    assert await item_on_hand(client, admin_headers, drug) == 7


async def test_be_rule_02_batch_count_above_on_hand_stores_positive_difference(
        client, admin_headers, drug):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 10)

    # Act
    events = await post_ok(client, admin_headers,
                           event("COUNT_ADJUST", drug, 12, batch_id=created["batch_id"]))

    # Assert
    assert (events[0]["quantity"], events[0]["delta_sign"]) == (2, 1)
    assert await item_on_hand(client, admin_headers, drug) == 12


async def test_be_rule_02_zero_difference_count_is_recorded_with_quantity_zero(
        client, admin_headers, drug):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 10)

    # Act
    events = await post_ok(client, admin_headers,
                           event("COUNT_ADJUST", drug, 10, batch_id=created["batch_id"]))

    # Assert
    assert events[0]["status"] == "ACCEPTED"
    assert events[0]["quantity"] == 0
    assert await item_on_hand(client, admin_headers, drug) == 10


async def test_be_rule_02_counted_zero_empties_the_batch(client, admin_headers, drug):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 10)

    # Act
    await post_ok(client, admin_headers,
                  event("COUNT_ADJUST", drug, 0, batch_id=created["batch_id"]))

    # Assert
    assert await item_on_hand(client, admin_headers, drug) == 0


async def test_be_rule_02_item_level_shortfall_is_removed_fefo_with_group(client,
                                                                          admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 5, "SOON", expiry=SOON)
    await stock_in(client, admin_headers, drug, 10, "LATE", expiry=LATER)
    payload = event("COUNT_ADJUST", drug, 8)  # on-hand 15, counted 8 -> remove 7

    # Act
    events = await post_ok(client, admin_headers, payload)

    # Assert
    assert [(e["quantity"], e["delta_sign"]) for e in events] == [(5, -1), (2, -1)]
    assert {e["group_id"] for e in events} == {payload["id"]}
    assert await batch_on_hand(client, admin_headers, drug) == {"LATE": 8}


async def test_be_rule_02_item_level_surplus_goes_to_newest_batch(client, admin_headers,
                                                                  consumable):
    # Arrange
    await stock_in(client, admin_headers, consumable, 5, "OLD", occurred_at=ago(days=10))
    newest = await stock_in(client, admin_headers, consumable, 5, "NEW", occurred_at=ago(days=1))

    # Act
    events = await post_ok(client, admin_headers, event("COUNT_ADJUST", consumable, 13))

    # Assert
    assert len(events) == 1
    assert (events[0]["batch_id"], events[0]["quantity"], events[0]["delta_sign"]) == (
        newest["batch_id"], 3, 1)
    assert await batch_on_hand(client, admin_headers, consumable) == {"OLD": 5, "NEW": 8}


async def test_be_rule_02_item_level_count_is_logged(client, admin_headers, drug, caplog):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    caplog.set_level(logging.INFO, logger="app.ledger")

    # Act
    await post_ok(client, admin_headers, event("COUNT_ADJUST", drug, 6))

    # Assert
    records = [r for r in caplog.records if r.name == "app.ledger"]
    assert len(records) == 1
    message = records[0].getMessage()
    assert "item-level count" in message
    assert str(drug.id) in message
    assert "counted=6" in message and "on_hand=10" in message


async def test_be_rule_02_batch_level_count_is_not_logged_as_item_level(client, admin_headers,
                                                                        drug, caplog):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 10)
    caplog.set_level(logging.INFO, logger="app.ledger")

    # Act
    await post_ok(client, admin_headers,
                  event("COUNT_ADJUST", drug, 6, batch_id=created["batch_id"]))

    # Assert
    assert not [r for r in caplog.records if "item-level count" in r.getMessage()]


async def test_be_rule_02_item_level_zero_difference_has_no_batch(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)

    # Act
    events = await post_ok(client, admin_headers, event("COUNT_ADJUST", drug, 10))

    # Assert
    assert (events[0]["status"], events[0]["quantity"], events[0]["batch_id"]) == (
        "ACCEPTED", 0, None)


async def test_be_rule_02_negative_counted_quantity_is_rejected(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)

    # Act
    events = await post_ok(client, admin_headers, event("COUNT_ADJUST", drug, -1))

    # Assert
    assert (events[0]["status"], events[0]["reject_reason"]) == ("REJECTED", "VALIDATION_ERROR")


async def test_be_rule_02_surplus_with_no_batch_to_add_to_is_rejected(client, admin_headers,
                                                                      drug):
    # Arrange
    payload = event("COUNT_ADJUST", drug, 4)  # no batches exist yet

    # Act
    events = await post_ok(client, admin_headers, payload)

    # Assert
    assert (events[0]["status"], events[0]["reject_reason"]) == ("REJECTED", "VALIDATION_ERROR")
