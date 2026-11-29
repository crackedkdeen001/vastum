"""USAGE / WASTE: BE-RULE-03 (FEFO/FIFO auto-pick, split), 04 (value), 05 (validation)."""
import uuid
from datetime import timedelta

import pytest

from tests.support.factories import make_department, make_item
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
EXPIRED = lagos_today() - timedelta(days=2)


async def test_be_rule_03_usage_without_batch_picks_earliest_expiry(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10, "LATE", expiry=LATER)
    await stock_in(client, admin_headers, drug, 10, "SOON", expiry=SOON)

    # Act
    events = await post_ok(client, admin_headers, event("USAGE", drug, 4))

    # Assert
    assert len(events) == 1
    assert await batch_on_hand(client, admin_headers, drug) == {"SOON": 6, "LATE": 10}


async def test_be_rule_03_items_without_expiry_use_earliest_received(client, admin_headers,
                                                                     consumable):
    # Arrange
    for number, days_ago in (("NEW", 1), ("OLD", 5)):
        payload = event("STOCK_IN", consumable, 10, batch_number=number, unit_cost_kobo=50)
        payload["occurred_at"] = ago(days=days_ago)
        await post_ok(client, admin_headers, payload)

    # Act
    await post_ok(client, admin_headers, event("USAGE", consumable, 3))

    # Assert
    assert await batch_on_hand(client, admin_headers, consumable) == {"OLD": 7, "NEW": 10}


async def test_be_rule_03_usage_split_across_batches_shares_group_id(client, admin_headers,
                                                                     drug, emergency):
    # Arrange
    await stock_in(client, admin_headers, drug, 5, "SOON", expiry=SOON)
    await stock_in(client, admin_headers, drug, 10, "LATE", expiry=LATER)
    payload = event("USAGE", drug, 8, department_id=emergency)

    # Act
    events = await post_ok(client, admin_headers, payload)

    # Assert
    assert [e["quantity"] for e in events] == [5, 3]
    assert events[0]["id"] == payload["id"]
    assert {e["group_id"] for e in events} == {payload["id"]}
    assert len({e["id"] for e in events}) == 2
    assert all(e["department_id"] == str(emergency.id) for e in events)
    assert await batch_on_hand(client, admin_headers, drug) == {"LATE": 7}


async def test_be_rule_03_single_batch_usage_has_no_group_id(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)

    # Act
    events = await post_ok(client, admin_headers, event("USAGE", drug, 2))

    # Assert
    assert events[0]["group_id"] is None


async def test_be_rule_03_usage_auto_pick_skips_expired_batches(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10, "EXPIRED", expiry=EXPIRED)
    await stock_in(client, admin_headers, drug, 10, "GOOD", expiry=LATER)

    # Act
    await post_ok(client, admin_headers, event("USAGE", drug, 4))

    # Assert
    assert await batch_on_hand(client, admin_headers, drug) == {"EXPIRED": 10, "GOOD": 6}


async def test_be_rule_03_usage_with_only_expired_stock_is_insufficient(client, admin_headers,
                                                                        drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10, "EXPIRED", expiry=EXPIRED)

    # Act
    events = await post_ok(client, admin_headers, event("USAGE", drug, 1))

    # Assert
    assert (events[0]["status"], events[0]["reject_reason"]) == ("REJECTED", "INSUFFICIENT_STOCK")


async def test_be_rule_03_waste_auto_pick_includes_expired_batch_first(client, admin_headers,
                                                                       drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10, "EXPIRED", expiry=EXPIRED)
    await stock_in(client, admin_headers, drug, 10, "GOOD", expiry=LATER)

    # Act
    await post_ok(client, admin_headers, event("WASTE", drug, 10, waste_reason="EXPIRED"))

    # Assert
    assert await batch_on_hand(client, admin_headers, drug) == {"GOOD": 10}


async def test_be_ac_02_usage_above_on_hand_is_rejected_and_stored(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 3)
    payload = event("USAGE", drug, 5)

    # Act
    events = await post_ok(client, admin_headers, payload)
    stored = await client.get("/api/v1/events?status=REJECTED", headers=admin_headers)

    # Assert
    assert (events[0]["status"], events[0]["reject_reason"]) == ("REJECTED", "INSUFFICIENT_STOCK")
    assert [e["id"] for e in stored.json()["data"]] == [payload["id"]]
    assert await item_on_hand(client, admin_headers, drug) == 3


async def test_be_rule_05_explicit_batch_above_its_on_hand_is_insufficient(client,
                                                                           admin_headers, drug):
    # Arrange
    small = await stock_in(client, admin_headers, drug, 2, "SMALL", expiry=SOON)
    await stock_in(client, admin_headers, drug, 50, "BIG", expiry=LATER)

    # Act
    events = await post_ok(client, admin_headers,
                           event("USAGE", drug, 5, batch_id=small["batch_id"]))

    # Assert
    assert events[0]["reject_reason"] == "INSUFFICIENT_STOCK"


async def test_be_rule_05_explicit_batch_is_used_as_given(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10, "SOON", expiry=SOON)
    late = await stock_in(client, admin_headers, drug, 10, "LATE", expiry=LATER)

    # Act
    await post_ok(client, admin_headers, event("USAGE", drug, 4, batch_id=late["batch_id"]))

    # Assert
    assert await batch_on_hand(client, admin_headers, drug) == {"SOON": 10, "LATE": 6}


async def test_be_rule_05_waste_without_reason_is_reason_required(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)

    # Act
    events = await post_ok(client, admin_headers, event("WASTE", drug, 1))

    # Assert
    assert (events[0]["status"], events[0]["reject_reason"]) == ("REJECTED", "REASON_REQUIRED")


async def test_be_rule_04_waste_value_is_quantity_times_batch_cost(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10, cost=250_000)

    # Act
    events = await post_ok(client, admin_headers,
                           event("WASTE", drug, 3, waste_reason="DAMAGED"))

    # Assert
    assert events[0]["waste_value_kobo"] == 750_000
    assert events[0]["waste_reason"] == "DAMAGED"


async def test_be_rule_04_split_waste_values_each_part_at_its_batch_cost(client, admin_headers,
                                                                         drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 2, "SOON", expiry=SOON, cost=100)
    await stock_in(client, admin_headers, drug, 10, "LATE", expiry=LATER, cost=300)

    # Act
    events = await post_ok(client, admin_headers, event("WASTE", drug, 5, waste_reason="LOST"))

    # Assert
    assert [e["waste_value_kobo"] for e in events] == [200, 900]


@pytest.mark.parametrize("quantity", [0, -3])
async def test_be_rule_05_non_positive_quantity_is_rejected_and_stored(client, admin_headers,
                                                                       drug, quantity):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)

    # Act
    events = await post_ok(client, admin_headers, event("USAGE", drug, quantity))

    # Assert
    assert (events[0]["status"], events[0]["reject_reason"]) == ("REJECTED", "VALIDATION_ERROR")
    assert events[0]["quantity"] == quantity


async def test_be_rule_05_inactive_department_is_invalid_reference(client, db, admin_headers,
                                                                   drug, facility):
    # Arrange
    closed = await make_department(db, facility, "Closed Ward", is_active=False)
    await stock_in(client, admin_headers, drug, 10)

    # Act
    events = await post_ok(client, admin_headers, event("USAGE", drug, 1, department_id=closed))

    # Assert
    assert (events[0]["status"], events[0]["reject_reason"]) == ("REJECTED", "INVALID_REFERENCE")


async def test_be_rule_05_other_facility_department_is_stored_without_it(client, db,
                                                                         admin_headers, drug,
                                                                         other_facility):
    # Arrange
    foreign = await make_department(db, other_facility, "Foreign Ward")
    await stock_in(client, admin_headers, drug, 10)

    # Act
    events = await post_ok(client, admin_headers, event("USAGE", drug, 1, department_id=foreign))

    # Assert
    assert events[0]["reject_reason"] == "INVALID_REFERENCE"
    assert events[0]["department_id"] is None


async def test_be_rule_05_inactive_item_is_rejected_and_stored(client, db, admin_headers,
                                                               facility):
    # Arrange
    retired = await make_item(db, facility, "Retired", category="consumable", is_active=False)

    # Act
    events = await post_ok(client, admin_headers,
                           event("STOCK_IN", retired, 5, batch_number="R1", unit_cost_kobo=10))

    # Assert
    assert (events[0]["status"], events[0]["reject_reason"]) == ("REJECTED", "INVALID_REFERENCE")


async def test_be_rule_05_batch_of_another_item_is_invalid_reference(client, admin_headers,
                                                                     drug, consumable):
    # Arrange
    other = await stock_in(client, admin_headers, consumable, 10, "GL-1")

    # Act
    events = await post_ok(client, admin_headers,
                           event("USAGE", drug, 1, batch_id=other["batch_id"]))

    # Assert
    assert events[0]["reject_reason"] == "INVALID_REFERENCE"
    assert events[0]["batch_id"] is None


async def test_be_rule_05_unknown_batch_is_invalid_reference(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)

    # Act
    events = await post_ok(client, admin_headers,
                           event("USAGE", drug, 1, batch_id=str(uuid.uuid4())))

    # Assert
    assert events[0]["reject_reason"] == "INVALID_REFERENCE"


async def test_waste_reason_on_usage_is_ignored(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)

    # Act
    events = await post_ok(client, admin_headers,
                           event("USAGE", drug, 1, waste_reason="DAMAGED"))

    # Assert
    assert events[0]["status"] == "ACCEPTED"
    assert events[0]["waste_reason"] is None
    assert events[0]["waste_value_kobo"] is None
