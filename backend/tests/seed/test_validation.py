"""Seed validation helpers (DA-SYN-08/09 checks, BE-RULE-10 stockouts) on hand-built ledgers."""
import uuid
from datetime import UTC, date, datetime

import pytest

from app.schemas.events import EventIn
from app.seed.validation import (
    ExpiryRates,
    expiry_rates,
    expiry_target_checks,
    negative_batches,
    other_waste_rate,
    stockout_days,
)
from app.services.ledger import Actor, apply_event
from tests.support.factories import make_department, make_item

T0 = datetime(2019, 3, 4, 9, 0, tzinfo=UTC)


def _at(day: int, hour: int = 9) -> datetime:
    return T0.replace(day=day, hour=hour)


async def _log(db, actor, item, type_, qty, when, **fields):
    data = EventIn(id=uuid.uuid4(), type=type_, item_id=item.id, quantity=qty,
                   occurred_at=when, **fields)
    return (await apply_event(db, actor, data, source="IMPORT")).events


@pytest.fixture
def actor(admin):
    return Actor(user_id=admin.id, facility_id=admin.facility_id, role="admin")


@pytest.fixture
async def theatre(db, facility):
    return await make_department(db, facility, "Theatre")


async def test_da_syn_08_expiry_rates_by_value_for_drugs_and_theatre(db, facility, actor,
                                                                    theatre, pharmacy):
    # Arrange: a Theatre drug (13 of 100 expire) and a Pharmacy drug (5 of 100 expire)
    propofol = await make_item(db, facility, "Propofol", category="drug")
    amox = await make_item(db, facility, "Amoxicillin", category="drug")
    gauze = await make_item(db, facility, "Gauze", category="consumable", base_unit="pack")
    await _log(db, actor, propofol, "STOCK_IN", 100, _at(4), batch_number="P1",
               expiry_date=date(2019, 3, 10), unit_cost_kobo=2_000, department_id=theatre.id)
    await _log(db, actor, amox, "STOCK_IN", 100, _at(4), batch_number="A1",
               expiry_date=date(2019, 3, 10), unit_cost_kobo=1_000, department_id=pharmacy.id)
    await _log(db, actor, gauze, "STOCK_IN", 50, _at(4), batch_number="G1",
               unit_cost_kobo=500, department_id=theatre.id)
    await _log(db, actor, propofol, "USAGE", 87, _at(5), department_id=theatre.id)
    await _log(db, actor, amox, "USAGE", 95, _at(5), department_id=pharmacy.id)
    await _log(db, actor, propofol, "WASTE", 13, _at(12), waste_reason="EXPIRED",
               department_id=theatre.id)
    await _log(db, actor, amox, "WASTE", 5, _at(12), waste_reason="EXPIRED",
               department_id=pharmacy.id)

    # Act
    rates = await expiry_rates(db, facility.id)

    # Assert: drugs (26,000 + 5,000) / (200,000 + 100,000); Theatre 26,000 / (200,000 + 25,000)
    assert rates.drug == pytest.approx(31_000 / 300_000)
    assert rates.theatre == pytest.approx(26_000 / 225_000)


def test_da_syn_08_target_checks_allow_two_points_either_side():
    # Arrange
    good = ExpiryRates(drug=0.051, theatre=0.149)
    bad = ExpiryRates(drug=0.125, theatre=0.105)

    # Act
    good_checks = expiry_target_checks(good)
    bad_checks = expiry_target_checks(bad)

    # Assert
    assert all(c.passed for c in good_checks)
    assert not any(c.passed for c in bad_checks)


async def test_da_syn_09_other_waste_rate_excludes_expiry(db, facility, actor, consumable,
                                                          emergency):
    # Arrange
    await _log(db, actor, consumable, "STOCK_IN", 1_000, _at(4), batch_number="B1",
               expiry_date=date(2019, 3, 6), unit_cost_kobo=100)
    await _log(db, actor, consumable, "USAGE", 500, _at(5), department_id=emergency.id)
    await _log(db, actor, consumable, "WASTE", 15, _at(5, 12), waste_reason="DAMAGED")
    await _log(db, actor, consumable, "WASTE", 485, _at(11), waste_reason="EXPIRED")

    # Act
    rate = await other_waste_rate(db, facility.id)

    # Assert
    assert rate == pytest.approx(15 / 500)


async def test_be_rule_10_stockout_is_one_per_item_per_day(db, facility, actor, consumable,
                                                           drug, emergency):
    # Arrange
    await _log(db, actor, consumable, "STOCK_IN", 10, _at(4), batch_number="B1",
               unit_cost_kobo=100)
    await _log(db, actor, consumable, "USAGE", 10, _at(5), department_id=emergency.id)  # -> 0
    await _log(db, actor, consumable, "USAGE", 3, _at(5, 11), department_id=emergency.id)
    await _log(db, actor, consumable, "USAGE", 4, _at(5, 12), department_id=emergency.id)
    await _log(db, actor, drug, "USAGE", 4, _at(6), department_id=emergency.id)  # rejected

    # Act
    days = await stockout_days(db, facility.id)

    # Assert
    assert sorted(days) == sorted([(consumable.id, date(2019, 3, 5)),
                                   (drug.id, date(2019, 3, 6))])


async def test_be_seed_03_negative_batches_is_zero_for_a_valid_ledger(db, facility, actor,
                                                                      consumable):
    # Arrange
    await _log(db, actor, consumable, "STOCK_IN", 10, _at(4), batch_number="B1",
               unit_cost_kobo=100)
    await _log(db, actor, consumable, "USAGE", 10, _at(5))

    # Act / Assert
    assert await negative_batches(db, facility.id) == 0


async def test_be_seed_03_negative_batches_finds_a_late_event_conflict(db, facility, actor,
                                                                       consumable):
    # Arrange: a late usage logged before a later one, so the balance dips (BE-RULE-07)
    await _log(db, actor, consumable, "STOCK_IN", 10, _at(4), batch_number="B1",
               unit_cost_kobo=100)
    await _log(db, actor, consumable, "USAGE", 8, _at(6))
    await _log(db, actor, consumable, "USAGE", 5, _at(5))

    # Act / Assert
    assert await negative_batches(db, facility.id) == 1
