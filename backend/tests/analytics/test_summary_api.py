"""BE-API-20 /analytics/summary: DA-MET-01…07 over a Lagos-date period, and BE-AC-05."""
from datetime import date, timedelta

import pytest
from sqlalchemy import text

from tests.analytics.conftest import MARCH_1, MARCH_31
from tests.support.analytics_helpers import (
    lagos_at,
    log,
    receive,
    reverse,
    summary,
    utc_at,
)
from tests.support.factories import headers_for, make_item, make_user
from tests.support.ledger_helpers import ago, lagos_today

TODAY = lagos_today()


async def test_be_api_20_da_met_01_to_04_for_march(client, viewer_headers, march):
    # Arrange: see the march fixture in conftest.py for the hand-computed numbers.

    # Act
    body = await summary(client, viewer_headers, MARCH_1, MARCH_31)

    # Assert
    assert body["from"] == "2024-03-01"
    assert body["to"] == "2024-03-31"
    assert body["total_spend_kobo"] == 70_000      # DA-MET-01
    assert body["waste_value_kobo"] == 4_000       # DA-MET-02 (M1)
    assert body["usage_value_kobo"] == 16_000
    assert body["expiry_loss_kobo"] == 1_000       # DA-MET-04 (M3)
    assert body["stockout_events"] == 0            # DA-MET-05 (M4)


async def test_be_api_20_summary_waste_rate_uses_consumption(client, viewer_headers, march):
    # Arrange: waste 4,000 ÷ (usage 16,000 + waste 4,000). Spend (70,000) is not the base.

    # Act
    body = await summary(client, viewer_headers, MARCH_1, MARCH_31)

    # Assert
    assert body["waste_rate"] == pytest.approx(0.2)


async def test_be_api_20_period_bounds_are_inclusive_lagos_dates(client, viewer_headers, march):
    # Arrange: only 2024-04-01..02 (the April stock-in and expired waste).

    # Act
    april = await summary(client, viewer_headers, date(2024, 4, 1), date(2024, 4, 2))
    one_day = await summary(client, viewer_headers, date(2024, 3, 7), date(2024, 3, 7))

    # Assert
    assert (april["total_spend_kobo"], april["waste_value_kobo"],
            april["expiry_loss_kobo"]) == (2_000, 400, 400)
    assert april["waste_rate"] == pytest.approx(1.0)
    assert (one_day["waste_value_kobo"], one_day["expiry_loss_kobo"]) == (1_000, 1_000)


async def test_be_api_20_event_at_2330_utc_belongs_to_the_next_lagos_day(client, admin_headers,
                                                                        viewer_headers,
                                                                        consumable):
    # Arrange: 23:30 UTC on 31 March = 00:30 on 1 April in Lagos.
    await receive(client, admin_headers, consumable, 5, "B", utc_at(date(2024, 3, 31), 23, 30),
                  cost=100)
    # 23:30 UTC on 29 Feb = 00:30 on 1 March in Lagos.
    await receive(client, admin_headers, consumable, 2, "C", utc_at(date(2024, 2, 29), 23, 30),
                  cost=100)

    # Act
    march = await summary(client, viewer_headers, MARCH_1, MARCH_31)
    april_1 = await summary(client, viewer_headers, date(2024, 4, 1), date(2024, 4, 1))

    # Assert
    assert march["total_spend_kobo"] == 200
    assert april_1["total_spend_kobo"] == 500


async def test_be_api_20_reversed_events_are_netted_out(client, admin_headers, viewer_headers,
                                                       consumable):
    # Arrange
    await receive(client, admin_headers, consumable, 20, "B", ago(days=3), cost=500)
    wrong = await log(client, admin_headers, "WASTE", consumable, 4, ago(days=2),
                      waste_reason="EXPIRED")
    await reverse(client, admin_headers, wrong["id"])
    await log(client, admin_headers, "WASTE", consumable, 2, ago(days=1), waste_reason="DAMAGED")
    wrong_in = await receive(client, admin_headers, consumable, 1, "TYPO", ago(hours=5), cost=9)
    await reverse(client, admin_headers, wrong_in["id"])

    # Act
    body = await summary(client, viewer_headers, TODAY - timedelta(days=10), TODAY)

    # Assert
    assert body["waste_value_kobo"] == 1_000
    assert body["expiry_loss_kobo"] == 0
    assert body["total_spend_kobo"] == 10_000


async def test_be_api_20_empty_period_returns_zeros(client, viewer_headers, march):
    # Arrange: nothing was logged in 2019.

    # Act
    body = await summary(client, viewer_headers, date(2019, 1, 1), date(2019, 12, 31))

    # Assert
    assert {k: body[k] for k in ("total_spend_kobo", "waste_value_kobo", "usage_value_kobo",
                                 "waste_rate", "expiry_loss_kobo", "stockout_events")} == {
        "total_spend_kobo": 0, "waste_value_kobo": 0, "usage_value_kobo": 0, "waste_rate": 0,
        "expiry_loss_kobo": 0, "stockout_events": 0}


async def test_be_api_20_new_facility_returns_zeros(client, admin_headers):
    # Arrange: a facility with no items or events.

    # Act
    body = await summary(client, admin_headers, date(2024, 1, 1), date(2024, 12, 31))

    # Assert
    assert body["total_spend_kobo"] == 0
    assert body["items_near_expiry"] == 0
    assert body["items_below_reorder"] == 0


async def test_be_api_20_da_met_05_stockout_events_counts_item_days_in_period(
        client, admin_headers, viewer_headers, consumable, drug):
    # Arrange: gloves out on 2 and 3 June (2 item-days); the drug out on 3 June (1);
    # a gloves stockout on 1 July falls outside the period.
    june = [date(2023, 6, d) for d in range(1, 4)]
    await receive(client, admin_headers, consumable, 1, "G", lagos_at(june[0], 9), cost=1)
    await log(client, admin_headers, "USAGE", consumable, 1, lagos_at(june[1]))
    await log(client, admin_headers, "USAGE", consumable, 1, lagos_at(june[2]))
    await receive(client, admin_headers, drug, 1, "D", lagos_at(june[0], 9), cost=1)
    await log(client, admin_headers, "USAGE", drug, 1, lagos_at(june[2]))
    await log(client, admin_headers, "USAGE", consumable, 1, lagos_at(date(2023, 7, 1)))

    # Act
    body = await summary(client, viewer_headers, date(2023, 6, 1), date(2023, 6, 30))

    # Assert
    assert body["stockout_events"] == 3


async def test_be_api_20_da_met_06_items_near_expiry(client, db, admin_headers, viewer_headers,
                                                    facility):
    # Arrange
    edge = await make_item(db, facility, "Edge", category="consumable")
    beyond = await make_item(db, facility, "Beyond", category="consumable")
    expired = await make_item(db, facility, "Expired", category="consumable")
    empty = await make_item(db, facility, "Empty", category="consumable")
    await receive(client, admin_headers, edge, 1, "E1", ago(hours=2), cost=1,
                  expiry=TODAY + timedelta(days=30))
    await receive(client, admin_headers, edge, 1, "E2", ago(hours=2), cost=1,
                  expiry=TODAY + timedelta(days=5))  # same item counts once
    await receive(client, admin_headers, beyond, 1, "B", ago(hours=2), cost=1,
                  expiry=TODAY + timedelta(days=31))
    await receive(client, admin_headers, expired, 1, "X", ago(days=10), cost=1,
                  expiry=TODAY - timedelta(days=1))
    used = await receive(client, admin_headers, empty, 1, "U", ago(hours=2), cost=1,
                         expiry=TODAY + timedelta(days=3))
    await log(client, admin_headers, "USAGE", empty, 1, ago(hours=1), batch_id=used["batch_id"])

    # Act
    body = await summary(client, viewer_headers, TODAY, TODAY)

    # Assert: Edge and Expired.
    assert body["items_near_expiry"] == 2


async def test_be_api_20_da_met_07_items_below_reorder(client, db, admin_headers, viewer_headers,
                                                      facility):
    # Arrange
    at_level = await make_item(db, facility, "At level", category="consumable", reorder_level=10)
    above = await make_item(db, facility, "Above", category="consumable", reorder_level=10)
    await make_item(db, facility, "No level", category="consumable")
    await make_item(db, facility, "Never stocked", category="consumable", reorder_level=5)
    await make_item(db, facility, "Retired", category="consumable", reorder_level=5,
                    is_active=False)
    await receive(client, admin_headers, at_level, 10, "A", ago(hours=1), cost=1)
    await receive(client, admin_headers, above, 11, "B", ago(hours=1), cost=1)

    # Act
    body = await summary(client, viewer_headers, TODAY, TODAY)

    # Assert: "At level" (on-hand equal to the level) and "Never stocked" (0 ≤ 5).
    assert body["items_below_reorder"] == 2


async def test_be_api_20_tenancy(client, other_admin_headers, viewer_headers, march, other_item):
    # Arrange
    await receive(client, other_admin_headers, other_item, 3, "X", lagos_at(date(2024, 3, 3)),
                  cost=1_000_000)

    # Act
    ours = await summary(client, viewer_headers, MARCH_1, MARCH_31)
    theirs = await summary(client, other_admin_headers, MARCH_1, MARCH_31)

    # Assert
    assert ours["total_spend_kobo"] == 70_000
    assert theirs["total_spend_kobo"] == 3_000_000
    assert theirs["waste_value_kobo"] == 0


async def test_be_ac_05_summary_equals_totals_computed_directly_from_the_views(
        client, db, admin_headers, viewer_headers, facility, march, consumable):
    # Arrange: March plus a stockout, a reversal and a reorder level.
    await db.execute(text("UPDATE item SET reorder_level = 100 WHERE id = :id"),
                     {"id": consumable.id})
    await log(client, admin_headers, "USAGE", consumable, 37, lagos_at(date(2024, 3, 20)))
    await log(client, admin_headers, "USAGE", consumable, 1, lagos_at(date(2024, 3, 21)))
    params = {"f": facility.id, "start": MARCH_1, "end": MARCH_31}
    period = "facility_id = :f AND lagos_date BETWEEN :start AND :end"

    # Act
    body = await summary(client, viewer_headers, MARCH_1, MARCH_31)
    valued = (await db.execute(text(f"""
        SELECT COALESCE(SUM(value_kobo) FILTER (WHERE type = 'STOCK_IN'), 0),
               COALESCE(SUM(value_kobo) FILTER (WHERE type = 'USAGE'), 0)
        FROM vw_event_valued WHERE {period}"""), params)).one()
    waste = (await db.execute(text(f"""
        SELECT COALESCE(SUM(value_kobo), 0),
               COALESCE(SUM(value_kobo) FILTER (WHERE waste_reason = 'EXPIRED'), 0)
        FROM vw_waste_detail WHERE {period}"""), params)).one()
    stockouts = await db.scalar(text(f"SELECT COUNT(*) FROM vw_stockouts WHERE {period}"), params)
    near = await db.scalar(text(
        "SELECT COUNT(DISTINCT item_id) FROM vw_stock_on_hand "
        "WHERE facility_id = :f AND on_hand > 0 AND days_to_expiry <= 30"), params)
    below = await db.scalar(text(
        "SELECT COUNT(*) FROM vw_item_stock WHERE facility_id = :f AND below_reorder"), params)

    # Assert
    assert body["total_spend_kobo"] == valued[0]
    assert body["usage_value_kobo"] == valued[1]
    assert body["waste_value_kobo"] == waste[0]
    assert body["expiry_loss_kobo"] == waste[1]
    assert body["waste_rate"] == pytest.approx(int(waste[0]) / int(valued[1] + waste[0]))
    assert body["stockout_events"] == stockouts == 2
    assert body["items_near_expiry"] == near
    assert body["items_below_reorder"] == below == 1


# ---- validation and permissions ------------------------------------------------------------

async def test_be_api_20_from_after_to_is_a_validation_error(client, viewer_headers):
    # Arrange: nothing.

    # Act
    response = await client.get("/api/v1/analytics/summary?from=2024-03-02&to=2024-03-01",
                                headers=viewer_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("query", ["", "?from=2024-03-01", "?from=2024-13-01&to=2024-12-31",
                                   "?from=yesterday&to=2024-01-01"])
async def test_be_api_20_missing_or_bad_dates_are_validation_errors(client, viewer_headers,
                                                                   query):
    # Arrange: nothing.

    # Act
    response = await client.get(f"/api/v1/analytics/summary{query}", headers=viewer_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_be_api_20_requires_authentication(client):
    # Arrange: no token.

    # Act
    response = await client.get("/api/v1/analytics/summary?from=2024-03-01&to=2024-03-31")

    # Assert
    assert response.status_code == 401


@pytest.mark.parametrize("role", ["admin", "logger", "viewer"])
async def test_be_api_20_every_role_can_read(client, db, facility, role):
    # Arrange
    headers = headers_for(await make_user(db, facility, role))

    # Act
    response = await client.get("/api/v1/analytics/summary?from=2024-03-01&to=2024-03-31",
                                headers=headers)

    # Assert
    assert response.status_code == 200
