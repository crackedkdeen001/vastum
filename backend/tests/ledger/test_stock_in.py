"""STOCK_IN: BE-API-10 batch create/reuse, BE-RULE-01, 04, 05."""
from datetime import timedelta

from sqlalchemy import func, select

from app.models.batch import Batch
from tests.support.factories import make_supplier
from tests.support.ledger_helpers import (
    batch_on_hand,
    event,
    item_on_hand,
    lagos_today,
    post_ok,
    stock_in,
)


async def test_be_rule_01_stock_in_creates_batch_and_adds_on_hand(client, db, admin_headers,
                                                                   drug, supplier):
    # Arrange
    expiry = lagos_today() + timedelta(days=200)
    payload = event("STOCK_IN", drug, 40, batch_number="CF-001",
                    expiry_date=expiry.isoformat(), unit_cost_kobo=250_000, supplier_id=supplier)

    # Act
    events = await post_ok(client, admin_headers, payload)

    # Assert
    assert len(events) == 1 and events[0]["status"] == "ACCEPTED"
    batch = await db.scalar(select(Batch).where(Batch.id == events[0]["batch_id"]))
    assert (batch.batch_number, batch.expiry_date, batch.unit_cost_kobo) == (
        "CF-001", expiry, 250_000)
    assert batch.supplier_id == supplier.id
    assert await item_on_hand(client, admin_headers, drug) == 40


async def test_be_api_10_stock_in_reuses_existing_batch_and_keeps_its_cost(client, db,
                                                                           admin_headers, drug):
    # Arrange
    first = await stock_in(client, admin_headers, drug, 10, "CF-001", cost=1_000)

    # Act
    second = await stock_in(client, admin_headers, drug, 5, "CF-001", cost=9_999)

    # Assert
    assert second["batch_id"] == first["batch_id"]
    count = await db.scalar(select(func.count()).select_from(Batch).where(Batch.item_id == drug.id))
    assert count == 1
    batch = await db.get(Batch, first["batch_id"])
    assert batch.unit_cost_kobo == 1_000
    assert await batch_on_hand(client, admin_headers, drug) == {"CF-001": 15}


async def test_be_rule_05_drug_stock_in_without_expiry_is_expiry_required(client, admin_headers,
                                                                          drug):
    # Arrange
    payload = event("STOCK_IN", drug, 10, batch_number="CF-002", unit_cost_kobo=1_000)

    # Act
    events = await post_ok(client, admin_headers, payload)

    # Assert
    assert events[0]["status"] == "REJECTED"
    assert events[0]["reject_reason"] == "EXPIRY_REQUIRED"
    assert events[0]["batch_id"] is None
    assert await item_on_hand(client, admin_headers, drug) == 0


async def test_be_rule_05_consumable_stock_in_without_expiry_is_accepted(client, admin_headers,
                                                                         consumable):
    # Arrange
    payload = event("STOCK_IN", consumable, 100, batch_number="GL-1", unit_cost_kobo=50)

    # Act
    events = await post_ok(client, admin_headers, payload)

    # Assert
    assert events[0]["status"] == "ACCEPTED"
    assert await item_on_hand(client, admin_headers, consumable) == 100


async def test_be_rule_05_expired_on_arrival_is_a_warning_only(client, admin_headers, drug):
    # Arrange
    yesterday = lagos_today() - timedelta(days=1)
    payload = event("STOCK_IN", drug, 10, batch_number="OLD-1",
                    expiry_date=yesterday.isoformat(), unit_cost_kobo=1_000)

    # Act
    events = await post_ok(client, admin_headers, payload)

    # Assert
    assert events[0]["status"] == "ACCEPTED"
    assert events[0]["warnings"] == ["EXPIRED_ON_ARRIVAL"]


async def test_be_api_10_stock_in_without_batch_number_is_rejected(client, admin_headers, drug):
    # Arrange
    payload = event("STOCK_IN", drug, 10, unit_cost_kobo=1_000,
                    expiry_date=(lagos_today() + timedelta(days=90)).isoformat())

    # Act
    events = await post_ok(client, admin_headers, payload)

    # Assert
    assert (events[0]["status"], events[0]["reject_reason"]) == ("REJECTED", "VALIDATION_ERROR")


async def test_be_api_10_new_batch_without_unit_cost_is_rejected(client, admin_headers,
                                                                 consumable):
    # Arrange
    payload = event("STOCK_IN", consumable, 10, batch_number="GL-2")

    # Act
    events = await post_ok(client, admin_headers, payload)

    # Assert
    assert (events[0]["status"], events[0]["reject_reason"]) == ("REJECTED", "VALIDATION_ERROR")


async def test_be_rule_05_supplier_from_other_facility_is_invalid_reference(
        client, db, admin_headers, consumable, other_facility):
    # Arrange
    foreign = await make_supplier(db, other_facility, "Foreign Supplies")
    payload = event("STOCK_IN", consumable, 10, batch_number="GL-3", unit_cost_kobo=50,
                    supplier_id=foreign)

    # Act
    events = await post_ok(client, admin_headers, payload)

    # Assert
    assert (events[0]["status"], events[0]["reject_reason"]) == ("REJECTED", "INVALID_REFERENCE")
    assert await item_on_hand(client, admin_headers, consumable) == 0


async def test_be_rule_04_stock_in_has_no_waste_value(client, admin_headers, drug):
    # Arrange / Act
    created = await stock_in(client, admin_headers, drug, 10)

    # Assert
    assert created["waste_value_kobo"] is None
    assert created["warnings"] == []
