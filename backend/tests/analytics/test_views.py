"""BE-VIEW-01, 03, 04, 05 and 09: the analytics views, read straight from the database."""
from datetime import date, timedelta

from sqlalchemy import text

from tests.support.analytics_helpers import (
    lagos_at,
    log,
    receive,
    reverse,
    this_monday,
    utc_at,
    view_rows,
)
from tests.support.factories import make_item
from tests.support.ledger_helpers import ago

ANALYTICS_VIEWS = ["vw_event_valued", "vw_stock_on_hand", "vw_spend_monthly", "vw_waste_detail",
                   "vw_usage_weekly", "vw_weekly_use_projection", "vw_expiry_risk",
                   "vw_stockouts", "vw_item_stock", "vw_facility_quarterly"]


async def test_be_view_all_analytics_views_exist_and_carry_facility_id(db):
    # Arrange
    query = text("SELECT table_name FROM information_schema.columns "
                 "WHERE table_schema = 'public' AND column_name = 'facility_id' "
                 "AND table_name LIKE 'vw\\_%'")

    # Act
    found = set((await db.execute(query)).scalars())

    # Assert
    assert set(ANALYTICS_VIEWS) <= found


# ---- BE-VIEW-01 vw_event_valued ------------------------------------------------------------

async def test_be_view_01_event_valued_has_value_names_and_lagos_date(db, facility, march, drug,
                                                                      emergency):
    # Arrange: march fixture logged a 30-unit USAGE of the drug (200 kobo) in Emergency.

    # Act
    rows = await view_rows(db, "vw_event_valued", facility,
                           "type = 'USAGE' AND item_id = :item", item=drug.id)

    # Assert
    assert len(rows) == 1
    row = rows[0]
    assert row["item_name"] == drug.name
    assert row["category"] == "drug"
    assert row["department_name"] == emergency.name
    assert row["unit_cost_kobo"] == 200
    assert row["value_kobo"] == 30 * 200
    assert row["signed_qty"] == -30
    assert row["lagos_date"] == date(2024, 3, 5)
    assert row["expiry_date"] == date(2031, 1, 1)


async def test_be_view_01_lagos_date_of_2330_utc_is_the_next_day(client, db, admin_headers,
                                                                 facility, consumable):
    # Arrange: 23:30 UTC on 31 March is 00:30 on 1 April in Lagos (UTC+1).
    stored = await receive(client, admin_headers, consumable, 5, "LATE-NIGHT",
                           utc_at(date(2024, 3, 31), 23, 30), cost=100)

    # Act
    rows = await view_rows(db, "vw_event_valued", facility, "id = :id", id=stored["id"])

    # Assert
    assert rows[0]["lagos_date"] == date(2024, 4, 1)


async def test_be_view_01_excludes_rejected_reversed_and_reversal_events(client, db,
                                                                         admin_headers, facility,
                                                                         consumable):
    # Arrange
    await receive(client, admin_headers, consumable, 5, "B", ago(days=3), cost=100)
    reversed_usage = await log(client, admin_headers, "USAGE", consumable, 2, ago(days=2))
    reversal = await reverse(client, admin_headers, reversed_usage["id"])
    rejected = await log(client, admin_headers, "USAGE", consumable, 999, ago(days=1))
    assert rejected["status"] == "REJECTED"

    # Act
    ids = {r["id"] for r in await view_rows(db, "vw_event_valued", facility)}

    # Assert
    assert len(ids) == 1
    assert {str(i) for i in ids}.isdisjoint({reversed_usage["id"], reversal["id"],
                                             rejected["id"]})


async def test_be_view_01_transfer_has_no_value_and_no_stock_effect(client, db, admin_headers,
                                                                    facility, consumable,
                                                                    emergency, pharmacy):
    # Arrange
    await receive(client, admin_headers, consumable, 5, "B", ago(days=2), cost=100)
    await log(client, admin_headers, "TRANSFER", consumable, 3, ago(days=1),
              department_id=pharmacy, to_department_id=emergency)

    # Act
    rows = await view_rows(db, "vw_event_valued", facility, "type = 'TRANSFER'")

    # Assert
    assert len(rows) == 1
    assert rows[0]["signed_qty"] == 0
    assert rows[0]["value_kobo"] is None
    assert rows[0]["to_department_name"] == emergency.name


# ---- BE-VIEW-03 vw_spend_monthly -----------------------------------------------------------

async def test_be_view_03_spend_monthly_by_item_department_month(db, facility, march, drug,
                                                                 emergency):
    # Arrange: see the march fixture.

    # Act
    rows = await view_rows(db, "vw_spend_monthly", facility, "item_id = :item",
                           order_by="month, department_name NULLS FIRST", item=drug.id)

    # Assert
    got = [(r["month"], r["department_name"], r["spend_kobo"], r["usage_qty"],
            r["usage_value_kobo"], r["waste_qty"], r["waste_value_kobo"]) for r in rows]
    assert got == [
        (date(2024, 3, 1), None, 20_000, 0, 0, 0, 0),
        (date(2024, 3, 1), emergency.name, 0, 30, 6_000, 5, 1_000),
        (date(2024, 4, 1), None, 2_000, 0, 0, 0, 0),
        (date(2024, 4, 1), emergency.name, 0, 0, 0, 2, 400),
    ]


# ---- BE-VIEW-04 vw_waste_detail ------------------------------------------------------------

async def test_be_view_04_waste_detail_row_per_waste_event(client, db, admin_headers, facility,
                                                           march, consumable, pharmacy):
    # Arrange: gloves weigh 25 g each.
    await db.execute(text("UPDATE item SET waste_weight_grams = 25 WHERE id = :id"),
                     {"id": consumable.id})

    # Act
    rows = await view_rows(db, "vw_waste_detail", facility, "id = :id",
                           id=march.gloves_waste["id"])

    # Assert
    row = rows[0]
    assert (row["item_name"], row["category"], row["department_name"], row["waste_reason"]) == (
        consumable.name, "consumable", pharmacy.name, "DAMAGED")
    assert row["quantity"] == 3
    assert row["value_kobo"] == 3_000
    assert row["weight_grams"] == 75
    assert row["lagos_date"] == date(2024, 3, 8)


async def test_be_ac_03_waste_value_is_quantity_times_batch_cost_for_every_row(
        client, db, admin_headers, facility, march, drug):
    # Arrange: a split waste across two batches with different costs.
    await receive(client, admin_headers, drug, 4, "CHEAP", lagos_at(date(2024, 5, 1)), cost=50,
                  expiry=date(2030, 1, 1))
    await log(client, admin_headers, "WASTE", drug, 10, lagos_at(date(2024, 5, 2)),
              waste_reason="SPOILED")

    # Act
    rows = await view_rows(db, "vw_waste_detail", facility)
    costs = dict((await db.execute(text("SELECT id, unit_cost_kobo FROM batch"))).all())

    # Assert
    assert len(rows) == 5  # 2 in March, 1 in April, the May waste split over 2 batches
    for row in rows:
        assert row["value_kobo"] == row["quantity"] * costs[row["batch_id"]]


# ---- BE-VIEW-05 vw_usage_weekly ------------------------------------------------------------

async def test_be_view_05_usage_weekly_is_dense_from_first_event_to_this_week(
        client, db, admin_headers, facility, consumable):
    # Arrange
    monday = this_monday()
    first_week = monday - timedelta(weeks=3)
    await receive(client, admin_headers, consumable, 100, "B", lagos_at(first_week, 9), cost=10)
    await log(client, admin_headers, "USAGE", consumable, 5,
              lagos_at(monday - timedelta(weeks=2) + timedelta(days=2)))
    await log(client, admin_headers, "USAGE", consumable, 3,
              lagos_at(monday - timedelta(weeks=2) + timedelta(days=6), 23, 0))
    await log(client, admin_headers, "USAGE", consumable, 4, ago(minutes=2))

    # Act
    rows = await view_rows(db, "vw_usage_weekly", facility, order_by="week_start")

    # Assert
    assert [(r["week_start"], r["usage_qty"]) for r in rows] == [
        (first_week, 0),
        (monday - timedelta(weeks=2), 8),
        (monday - timedelta(weeks=1), 0),
        (monday, 4),
    ]
    assert rows[0]["item_name"] == consumable.name


async def test_be_view_05_usage_weekly_nets_out_reversed_usage(client, db, admin_headers,
                                                               facility, consumable):
    # Arrange
    await receive(client, admin_headers, consumable, 10, "B", ago(minutes=30), cost=10)
    kept = await log(client, admin_headers, "USAGE", consumable, 2, ago(minutes=20))
    undone = await log(client, admin_headers, "USAGE", consumable, 7, ago(minutes=10))
    await reverse(client, admin_headers, undone["id"])

    # Act
    rows = await view_rows(db, "vw_usage_weekly", facility, "week_start = :w", w=this_monday())

    # Assert
    assert kept["status"] == "ACCEPTED"
    assert rows[0]["usage_qty"] == 2


# ---- BE-VIEW-09 vw_facility_quarterly ------------------------------------------------------

async def test_be_view_09_quarterly_by_category_department_with_system_code(
        db, facility, march, emergency, pharmacy):
    # Arrange
    await db.execute(text("UPDATE facility SET system_code = 'NGA-R01' WHERE id = :id"),
                     {"id": facility.id})

    # Act
    rows = await view_rows(db, "vw_facility_quarterly", facility,
                           order_by="year_quarter, category, department_name NULLS FIRST")

    # Assert
    got = [(r["system_code"], r["year_quarter"], r["category"], r["department_name"],
            r["usage_qty"], r["waste_qty"], r["waste_value_kobo"], r["spend_kobo"],
            r["stockout_days"]) for r in rows]
    assert got == [
        ("NGA-R01", "2024 Q1", "consumable", None, 0, 0, 0, 50_000, 0),
        ("NGA-R01", "2024 Q1", "consumable", pharmacy.name, 10, 3, 3_000, 0, 0),
        ("NGA-R01", "2024 Q1", "drug", None, 0, 0, 0, 20_000, 0),
        ("NGA-R01", "2024 Q1", "drug", emergency.name, 30, 5, 1_000, 0, 0),
        ("NGA-R01", "2024 Q2", "drug", None, 0, 0, 0, 2_000, 0),
        ("NGA-R01", "2024 Q2", "drug", emergency.name, 0, 2, 400, 0, 0),
    ]


async def test_be_view_09_quarterly_counts_stockout_days_in_the_triggering_department(
        client, db, admin_headers, facility, emergency):
    # Arrange: two stockout days in 2020 Q2, both triggered by Emergency.
    mask = await make_item(db, facility, "Mask", category="consumable")
    await receive(client, admin_headers, mask, 4, "M", lagos_at(date(2020, 4, 1)), cost=10)
    await log(client, admin_headers, "USAGE", mask, 4, lagos_at(date(2020, 4, 2)),
              department_id=emergency)
    rejected = await log(client, admin_headers, "USAGE", mask, 1, lagos_at(date(2020, 6, 30)),
                         department_id=emergency)
    assert rejected["reject_reason"] == "INSUFFICIENT_STOCK"

    # Act
    rows = await view_rows(db, "vw_facility_quarterly", facility,
                           "department_id = :dept", dept=emergency.id)

    # Assert
    assert [(r["year_quarter"], r["usage_qty"], r["stockout_days"]) for r in rows] == [
        ("2020 Q2", 4, 2)]


async def test_be_view_tenancy_views_only_show_rows_of_the_facility(client, db, facility,
                                                                    other_facility, march,
                                                                    other_admin_headers,
                                                                    other_item):
    # Arrange
    await receive(client, other_admin_headers, other_item, 7, "X", lagos_at(date(2024, 3, 3)),
                  cost=10)

    # Act
    ours = await view_rows(db, "vw_event_valued", facility)
    theirs = await view_rows(db, "vw_event_valued", other_facility)

    # Assert
    assert len(ours) == 8
    assert [(r["item_id"], r["value_kobo"]) for r in theirs] == [(other_item.id, 70)]
