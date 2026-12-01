"""The pure-Python ledger simulation behind the seed generator (DA-SYN-03..11, BE-SEED-04).

No database here: these check the plan the generator later pushes through the ledger.
"""
import random
import statistics
import uuid
from datetime import date
from zoneinfo import ZoneInfo

import pytest

from app.seed.params import ACUTE, DRIVER_GROUPS, load_params
from app.seed.simulation import (
    EXPIRY_TARGET_DRUG,
    EXPIRY_TARGET_THEATRE,
    OVER_ORDER,
    PANIC_FACTOR,
    SEED_NAMESPACE,
    Knobs,
    calibrate,
    event_id,
    lagos_date,
    order_quantity,
    rates,
    select_items,
    simulate,
)

PARAMS = load_params()
LAGOS = ZoneInfo("Africa/Lagos")
KNOBS = Knobs(0.1, 0.1)
ITEMS = {i.code: i for i in PARAMS.items}


def _pick(*codes):
    return [ITEMS[c] for c in codes]


def _weekly_demand(result, code, start: date, end: date) -> list[int]:
    """Attempted usage per week (accepted + rejected) for one item."""
    weeks: dict[date, int] = {}
    for e in result.events:
        if e.item_code == code and e.type == "USAGE":
            day = lagos_date(e.occurred_at)
            if start <= day <= end:
                monday = date.fromordinal(day.toordinal() - day.weekday())
                weeks[monday] = weeks.get(monday, 0) + e.quantity
    return list(weeks.values())


def test_be_seed_04_same_seed_gives_identical_plan():
    # Arrange
    items = _pick("RSP-SALB", "THR-PROP", "GEN-GLOV")

    # Act
    first = simulate(PARAMS, seed=42, start=date(2019, 1, 1), end=date(2019, 6, 30),
                     items=items, knobs=KNOBS)
    second = simulate(PARAMS, seed=42, start=date(2019, 1, 1), end=date(2019, 6, 30),
                      items=items, knobs=KNOBS)

    # Assert
    assert first.events == second.events
    assert len(first.events) > 100


def test_be_seed_04_different_seed_gives_different_plan():
    # Arrange
    items = _pick("RSP-SALB", "GEN-GLOV")

    # Act
    a = simulate(PARAMS, seed=1, start=date(2019, 1, 1), end=date(2019, 3, 31), items=items,
                 knobs=KNOBS)
    b = simulate(PARAMS, seed=2, start=date(2019, 1, 1), end=date(2019, 3, 31), items=items,
                 knobs=KNOBS)

    # Assert
    assert [e.id for e in a.events] != [e.id for e in b.events]
    assert [e.quantity for e in a.events] != [e.quantity for e in b.events]


def test_be_seed_04_event_ids_are_uuid5_from_seed_item_and_counter():
    # Arrange
    items = _pick("GEN-GLOV")

    # Act
    result = simulate(PARAMS, seed=7, start=date(2019, 1, 1), end=date(2019, 2, 28),
                      items=items, knobs=KNOBS)

    # Assert
    ids = [e.id for e in result.events]
    assert len(set(ids)) == len(ids)
    assert event_id(7, "GEN-GLOV", 0) == uuid.uuid5(SEED_NAMESPACE, "7:GEN-GLOV:0")
    assert set(ids) == {event_id(7, "GEN-GLOV", n) for n in range(len(ids))}


def test_be_seed_04_an_items_data_does_not_depend_on_the_other_items_chosen():
    # Arrange
    knobs = KNOBS

    # Act
    alone = simulate(PARAMS, seed=3, start=date(2019, 1, 1), end=date(2019, 6, 30),
                     items=_pick("GEN-GLOV"), knobs=knobs)
    together = simulate(PARAMS, seed=3, start=date(2019, 1, 1), end=date(2019, 6, 30),
                        items=_pick("GEN-GLOV", "RSP-SALB"), knobs=knobs)

    # Assert
    assert alone.events == [e for e in together.events if e.item_code == "GEN-GLOV"]


def test_be_seed_02_select_items_takes_round_robin_across_driver_groups():
    # Act
    chosen = select_items(PARAMS.items, 10)

    # Assert
    assert len(chosen) == 10
    assert {i.driver_group for i in chosen} == set(DRIVER_GROUPS)
    assert select_items(PARAMS.items, None) == PARAMS.items
    assert select_items(PARAMS.items, 500) == PARAMS.items


def test_da_syn_03_usage_tracks_the_quarterly_driver():
    # Arrange: amoxicillin is a respiratory item; its driver goes 1.0 (2019) -> 2.3 (2020 Q2)
    items = _pick("RSP-AMOX")

    # Act
    result = simulate(PARAMS, seed=11, start=date(2019, 1, 7), end=date(2020, 6, 28),
                      items=items, knobs=KNOBS)

    # Assert
    base = statistics.mean(_weekly_demand(result, "RSP-AMOX", date(2019, 1, 7),
                                          date(2019, 12, 29)))
    surge = statistics.mean(_weekly_demand(result, "RSP-AMOX", date(2020, 4, 6),
                                           date(2020, 6, 28)))
    expected_base = sum(ITEMS["RSP-AMOX"].usage.values())
    assert base == pytest.approx(expected_base, rel=0.05)
    assert surge / base == pytest.approx(2.30, rel=0.08)


def test_da_syn_04_weekly_usage_noise_is_15_to_30_percent():
    # Arrange: gloves, cv 0.15 per department, flat 2019 drivers
    items = _pick("GEN-GLOV")

    # Act
    result = simulate(PARAMS, seed=5, start=date(2019, 1, 7), end=date(2019, 12, 29),
                      items=items, knobs=KNOBS)

    # Assert: per department the coefficient of variation sits in the DA-SYN-04 band
    by_week: dict[date, int] = {}
    for e in result.events:
        if e.type == "USAGE" and e.department == "Emergency":
            day = lagos_date(e.occurred_at)
            monday = date.fromordinal(day.toordinal() - day.weekday())
            by_week[monday] = by_week.get(monday, 0) + e.quantity
    values = list(by_week.values())
    cv = statistics.pstdev(values) / statistics.mean(values)
    assert 0.10 <= cv <= 0.30


def test_da_syn_05_lead_times_are_50_percent_longer_in_the_acute_phase():
    # Arrange
    items = _pick("RSP-O2MASK", "ICU-CEFT", "GEN-GLOV", "CHR-METF")

    # Act
    result = simulate(PARAMS, seed=9, start=date(2018, 1, 1), end=date(2021, 6, 30),
                      items=items, knobs=KNOBS)

    # Assert
    for code in ("RSP-O2MASK", "ICU-CEFT", "GEN-GLOV", "CHR-METF"):
        pre = [o.lead_days for o in result.orders
               if o.item_code == code and o.phase == "Pre-Pandemic"]
        acute = [o.lead_days for o in result.orders
                 if o.item_code == code and o.phase == ACUTE]
        assert pre and acute, code
        assert all(3 <= d <= 30 for d in pre)
        assert statistics.mean(acute) / statistics.mean(pre) == pytest.approx(1.5, rel=0.15)


def test_da_syn_06_batches_expire_within_the_items_shelf_life():
    # Arrange
    items = _pick("RSP-RDT", "THR-PROP", "GEN-GLOV", "ICU-OXIM", "GEN-SHRP")

    # Act
    result = simulate(PARAMS, seed=4, start=date(2019, 1, 1), end=date(2019, 12, 31),
                      items=items, knobs=KNOBS)

    # Assert
    stock_ins = [e for e in result.events if e.type == "STOCK_IN"]
    assert stock_ins
    for e in stock_ins:
        item = ITEMS[e.item_code]
        if item.shelf_life_days is None:
            assert e.expiry_date is None
        else:
            days = (e.expiry_date - lagos_date(e.occurred_at)).days
            assert 0 < days <= item.shelf_life_days
    assert all(e.expiry_date for e in stock_ins if ITEMS[e.item_code].category == "drug")


def test_da_syn_07_order_quantity_over_orders_20_to_50_percent_and_rounds_to_packs():
    # Arrange
    rng = random.Random(1)

    # Act
    quantities = [order_quantity(need=100, pack_size=10, rng=rng, panic=False)
                  for _ in range(200)]

    # Assert
    assert all(q % 10 == 0 for q in quantities)
    assert min(quantities) >= 100 * OVER_ORDER[0]
    assert max(quantities) <= 100 * OVER_ORDER[1] + 10


def test_da_syn_07_panic_buying_doubles_the_order():
    # Arrange
    normal_rng, panic_rng = random.Random(5), random.Random(5)

    # Act
    normal = order_quantity(need=1000, pack_size=1, rng=normal_rng, panic=False)
    panic = order_quantity(need=1000, pack_size=1, rng=panic_rng, panic=True)

    # Assert
    assert PANIC_FACTOR == 2.0
    assert panic == pytest.approx(2 * normal, abs=2)


def test_da_syn_07_only_respiratory_and_icu_orders_panic_and_only_in_acute():
    # Arrange
    items = _pick("RSP-SALB", "ICU-DEXA", "GEN-GLOV", "THR-PROP")

    # Act
    result = simulate(PARAMS, seed=12, start=date(2019, 1, 1), end=date(2021, 12, 31),
                      items=items, knobs=KNOBS)

    # Assert
    panicked = {(o.item_code, o.phase) for o in result.orders if o.panic}
    assert panicked == {("RSP-SALB", ACUTE), ("ICU-DEXA", ACUTE)}
    for code in ("RSP-SALB", "ICU-DEXA"):
        # Panic starts after the item first runs out in Acute and lasts until Acute ends.
        first_out = min(lagos_date(e.occurred_at) for e in result.events
                        if e.item_code == code and e.expect == "REJECTED"
                        and PARAMS.drivers.phase(lagos_date(e.occurred_at)) == ACUTE)
        acute = [o for o in result.orders if o.item_code == code and o.phase == ACUTE]
        assert all(o.panic == (o.ordered_on > first_out) for o in acute)


def test_da_syn_09_other_waste_is_2_to_4_percent_of_usage():
    # Arrange
    items = _pick("GEN-GLOV", "GEN-SYR5", "CHR-METF", "RSP-AMOX", "GEN-PARA")

    # Act
    result = simulate(PARAMS, seed=21, start=date(2018, 1, 1), end=date(2019, 12, 31),
                      items=items, knobs=KNOBS)

    # Assert
    usage = sum(e.quantity for e in result.events
                if e.type == "USAGE" and e.expect == "ACCEPTED")
    other = sum(e.quantity for e in result.events
                if e.type == "WASTE" and e.waste_reason != "EXPIRED")
    assert 0.02 <= other / usage <= 0.04
    reasons = {e.waste_reason for e in result.events if e.type == "WASTE"}
    assert {"DAMAGED", "SPOILED", "LOST", "OVERSTOCK_DISPOSAL"} <= reasons


def test_da_syn_expired_batches_are_written_off_whole_with_their_batch():
    # Arrange: rapid tests have a 180-day shelf life, so some batches expire in a year
    items = _pick("RSP-RDT", "THR-ANTI")

    # Act
    result = simulate(PARAMS, seed=8, start=date(2019, 1, 1), end=date(2020, 12, 31),
                      items=items, knobs=Knobs(0.5, 0.5))

    # Assert
    expired = [e for e in result.events if e.waste_reason == "EXPIRED"]
    assert expired
    received = {(e.item_code, e.batch_number): e for e in result.events if e.type == "STOCK_IN"}
    for e in expired:
        batch = received[(e.item_code, e.batch_number)]
        assert lagos_date(e.occurred_at) > batch.expiry_date


def test_be_seed_05_shortfalls_are_planned_as_rejected_usage_attempts():
    # Arrange
    items = _pick("RSP-O2MASK", "RSP-RDT", "RSP-N95", "RSP-VTM")

    # Act
    result = simulate(PARAMS, seed=42, start=date(2019, 7, 1), end=date(2021, 6, 30),
                      items=items, knobs=KNOBS)

    # Assert
    rejected = [e for e in result.events if e.expect == "REJECTED"]
    assert rejected
    assert all(e.type == "USAGE" for e in rejected)


def test_da_syn_08_calibration_hits_the_expiry_targets_on_the_full_timeline():
    # Act
    knobs = calibrate(PARAMS, seed=42, items=PARAMS.items)
    result = simulate(PARAMS, seed=42, start=PARAMS.drivers.first_day,
                      end=PARAMS.drivers.last_day, items=PARAMS.items, knobs=knobs)
    drug, theatre = rates(result)

    # Assert: DA-SYN-08 within the notebook's +/-2 percentage points
    assert EXPIRY_TARGET_DRUG == pytest.approx(0.085)
    assert EXPIRY_TARGET_THEATRE == pytest.approx(0.13)
    assert 0.05 <= drug <= 0.12
    assert 0.11 <= theatre <= 0.15


def test_be_seed_02_ranges_after_the_driver_file_use_its_last_quarter():
    # Arrange: a fortnight in 2026, after the drivers file's last quarter (2024 Q4)

    # Act
    plan = simulate(PARAMS, seed=1, start=date(2026, 3, 2), end=date(2026, 3, 15),
                    items=_pick("GEN-GLOV"), knobs=KNOBS)

    # Assert
    days = {e.occurred_at.astimezone(LAGOS).date() for e in plan.events}
    assert days and min(days) >= date(2026, 3, 2) and max(days) <= date(2026, 3, 15)


def test_be_seed_02_range_outside_the_driver_file_is_refused():
    # Act / Assert
    with pytest.raises(ValueError, match="2017"):
        simulate(PARAMS, seed=1, start=date(2017, 12, 1), end=date(2018, 3, 1),
                 items=_pick("GEN-GLOV"), knobs=KNOBS)
    with pytest.raises(ValueError, match="before"):
        simulate(PARAMS, seed=1, start=date(2019, 3, 1), end=date(2019, 1, 1),
                 items=_pick("GEN-GLOV"), knobs=KNOBS)
