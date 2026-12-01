"""BE-VIEW-07 vw_stockouts and BE-RULE-10: one stockout event per item per Lagos day."""
from datetime import date

from tests.support.analytics_helpers import lagos_at, log, receive, reverse, utc_at, view_rows
from tests.support.ledger_helpers import ago

D1, D2, D3, D4 = (date(2023, 6, d) for d in (1, 2, 3, 4))


async def _days(db, facility, item=None):
    where, params = ("item_id = :i", {"i": item.id}) if item else ("", {})
    rows = await view_rows(db, "vw_stockouts", facility, where, order_by="lagos_date", **params)
    return [(r["lagos_date"], r["rejected_usage"], r["reached_zero"]) for r in rows]


async def test_be_rule_10_reaching_zero_and_rejected_usage_count_once_per_item_day(
        client, db, admin_headers, facility, consumable):
    # Arrange
    await receive(client, admin_headers, consumable, 10, "B", lagos_at(D1, 10), cost=10)
    await log(client, admin_headers, "USAGE", consumable, 10, lagos_at(D2, 10))  # reaches 0
    late = await log(client, admin_headers, "USAGE", consumable, 5, lagos_at(D2, 12))
    again = await log(client, admin_headers, "USAGE", consumable, 1, lagos_at(D3, 12))
    await receive(client, admin_headers, consumable, 5, "C", lagos_at(D4, 9), cost=10)
    await log(client, admin_headers, "USAGE", consumable, 2, lagos_at(D4, 10))  # leaves 3

    # Act
    days = await _days(db, facility)

    # Assert
    assert (late["reject_reason"], again["reject_reason"]) == ("INSUFFICIENT_STOCK",) * 2
    assert days == [(D2, True, True), (D3, True, False)]


async def test_be_rule_10_waste_to_zero_is_a_stockout(client, db, admin_headers, facility,
                                                     consumable):
    # Arrange
    await receive(client, admin_headers, consumable, 4, "B", lagos_at(D1, 10), cost=10)
    await log(client, admin_headers, "WASTE", consumable, 4, lagos_at(D2, 10),
              waste_reason="DAMAGED")

    # Act
    days = await _days(db, facility)

    # Assert
    assert days == [(D2, False, True)]


async def test_be_rule_10_zero_is_on_hand_across_batches_not_per_batch(client, db, admin_headers,
                                                                      facility, consumable):
    # Arrange: emptying one batch while another still has stock is not a stockout.
    first = await receive(client, admin_headers, consumable, 3, "A", lagos_at(D1, 9), cost=10)
    await receive(client, admin_headers, consumable, 3, "B", lagos_at(D1, 10), cost=10)
    await log(client, admin_headers, "USAGE", consumable, 3, lagos_at(D2),
              batch_id=first["batch_id"])

    # Act
    days = await _days(db, facility)

    # Assert
    assert days == []


async def test_be_rule_10_other_rejections_are_not_stockouts(client, db, admin_headers, facility,
                                                            consumable):
    # Arrange: a WASTE without reason is rejected, but not for lack of stock.
    await receive(client, admin_headers, consumable, 3, "A", lagos_at(D1, 9), cost=10)
    rejected = await log(client, admin_headers, "WASTE", consumable, 1, lagos_at(D2))

    # Act
    days = await _days(db, facility)

    # Assert
    assert rejected["reject_reason"] == "REASON_REQUIRED"
    assert days == []


async def test_be_rule_10_stockout_day_uses_the_lagos_date(client, db, admin_headers, facility,
                                                          consumable):
    # Arrange: 23:30 UTC on 1 June is 00:30 on 2 June in Lagos.
    await receive(client, admin_headers, consumable, 2, "A", lagos_at(D1, 9), cost=10)
    await log(client, admin_headers, "USAGE", consumable, 2, utc_at(D1, 23, 30))

    # Act
    days = await _days(db, facility)

    # Assert
    assert days == [(D2, False, True)]


async def test_be_rule_10_reversed_usage_does_not_cause_a_stockout(client, db, admin_headers,
                                                                  facility, consumable):
    # Arrange
    await receive(client, admin_headers, consumable, 5, "A", ago(days=3), cost=10)
    usage = await log(client, admin_headers, "USAGE", consumable, 5, ago(days=2))
    await reverse(client, admin_headers, usage["id"])

    # Act
    days = await _days(db, facility)

    # Assert
    assert days == []


async def test_be_rule_10_negative_stock_after_late_event_flags_the_later_day(
        client, db, admin_headers, facility, consumable):
    # Arrange: 10 in, 8 used on D3, then a late-synced usage of 5 on D2 (BE-RULE-07).
    await receive(client, admin_headers, consumable, 10, "A", lagos_at(D1, 9), cost=10)
    await log(client, admin_headers, "USAGE", consumable, 8, lagos_at(D3))
    late = await log(client, admin_headers, "USAGE", consumable, 5, lagos_at(D2))

    # Act
    days = await _days(db, facility)

    # Assert: D2 leaves 5; D3 leaves −3 (≤ 0).
    assert late["status"] == "ACCEPTED"
    assert days == [(D3, False, True)]


async def test_be_view_07_row_has_item_and_triggering_department(client, db, admin_headers,
                                                                facility, consumable, emergency,
                                                                pharmacy):
    # Arrange: Pharmacy empties the item at 10:00, Emergency is refused at 11:00.
    await receive(client, admin_headers, consumable, 2, "A", lagos_at(D1, 9), cost=10)
    await log(client, admin_headers, "USAGE", consumable, 2, lagos_at(D2, 10),
              department_id=pharmacy)
    await log(client, admin_headers, "USAGE", consumable, 1, lagos_at(D2, 11),
              department_id=emergency)

    # Act
    rows = await view_rows(db, "vw_stockouts", facility)

    # Assert
    assert len(rows) == 1
    assert (rows[0]["item_name"], rows[0]["category"]) == (consumable.name, "consumable")
    assert rows[0]["department_name"] == pharmacy.name


async def test_be_view_07_tenancy(client, db, other_facility, other_admin_headers, other_item,
                                  facility):
    # Arrange
    await receive(client, other_admin_headers, other_item, 1, "A", lagos_at(D1, 9), cost=10)
    await log(client, other_admin_headers, "USAGE", other_item, 1, lagos_at(D2))

    # Act
    ours = await _days(db, facility)
    theirs = await _days(db, other_facility)

    # Assert
    assert ours == []
    assert theirs == [(D2, False, True)]
