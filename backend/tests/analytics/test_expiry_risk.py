"""BE-VIEW-06 vw_expiry_risk, BE-RULE-09 and BE-API-23 /analytics/expiry-risk.

Interim projection (until the Phase 6 forecast): weekly use = USAGE in the last 8 complete
Monday-start Lagos weeks ÷ 8. Projected use up to a batch's expiry is
floor(weekly use × days_to_expiry ÷ 7), consumed by the item's batches in FEFO order.
"""
from dataclasses import dataclass
from datetime import timedelta

import pytest

from tests.support.analytics_helpers import get_ok, lagos_at, log, receive, this_monday, view_rows
from tests.support.factories import make_item
from tests.support.ledger_helpers import ago, lagos_today

TODAY = lagos_today()


@dataclass
class Shelf:
    expired: dict
    soon: dict
    later: dict
    old: dict


@pytest.fixture
async def shelf(client, admin_headers, drug) -> Shelf:
    """Weekly use 14 (112 used in the last 8 complete weeks), four batches with stock.

    FEFO order, cumulative on-hand H and projected demand D = floor(112 × days ÷ 56):
      EXPIRED (−5 d)  h=10   D=0    -> use 0,   at risk 10  (500 kobo)
      SOON    (14 d)  h=30   D=28   -> use 28,  at risk 2   (200 kobo)
      LATER   (35 d)  h=40   D=70   -> use 40,  at risk 0
      OLD    (400 d)  h=851  D=800  -> use 732, at risk 119 (11,900 kobo)
    """
    monday = this_monday()
    old = await receive(client, admin_headers, drug, 1_000, "OLD",
                        lagos_at(monday - timedelta(days=70)), cost=100,
                        expiry=TODAY + timedelta(days=400))
    use = {"batch_id": old["batch_id"]}
    await log(client, admin_headers, "USAGE", drug, 30, lagos_at(monday - timedelta(days=58)),
              **use)  # before the 8-week window
    await log(client, admin_headers, "USAGE", drug, 60, lagos_at(monday - timedelta(days=56), 0, 5),
              **use)  # first minutes of the window
    await log(client, admin_headers, "USAGE", drug, 52, lagos_at(monday - timedelta(days=1), 23),
              **use)  # last hour of the window
    await log(client, admin_headers, "USAGE", drug, 7, ago(minutes=1), **use)  # this week
    expired = await receive(client, admin_headers, drug, 10, "EXPIRED",
                            lagos_at(TODAY - timedelta(days=40)), cost=50,
                            expiry=TODAY - timedelta(days=5))
    soon = await receive(client, admin_headers, drug, 30, "SOON", ago(hours=3), cost=100,
                         expiry=TODAY + timedelta(days=14))
    later = await receive(client, admin_headers, drug, 40, "LATER", ago(hours=2), cost=200,
                          expiry=TODAY + timedelta(days=35))
    return Shelf(expired, soon, later, old)


def _by_batch(rows):
    return {r["batch_number"]: r for r in rows}


async def test_be_view_06_weekly_use_is_average_of_last_8_complete_weeks(db, facility, shelf,
                                                                        drug):
    # Arrange: see the shelf fixture (112 used inside the window, 37 outside it).

    # Act
    rows = await view_rows(db, "vw_weekly_use_projection", facility, "item_id = :i", i=drug.id)

    # Assert
    assert len(rows) == 1
    assert rows[0]["weekly_use"] == 14
    assert rows[0]["method"] == "AVG_LAST_8_WEEKS"


async def test_be_view_06_fefo_projection_and_at_risk_per_batch(db, facility, shelf):
    # Arrange: see the shelf fixture.

    # Act
    rows = _by_batch(await view_rows(db, "vw_expiry_risk", facility))

    # Assert
    got = {name: (r["on_hand"], r["projected_use_before_expiry"], r["at_risk_qty"],
                  r["at_risk_value_kobo"]) for name, r in rows.items()}
    assert got == {
        "EXPIRED": (10, 0, 10, 500),
        "SOON": (30, 28, 2, 200),
        "LATER": (40, 40, 0, 0),
        "OLD": (851, 732, 119, 11_900),
    }
    assert rows["SOON"]["days_to_expiry"] == 14
    assert rows["EXPIRED"]["is_expired"] is True
    assert rows["SOON"]["is_expired"] is False


async def test_be_rule_09_expired_on_shelf_is_fully_at_risk_until_written_off(
        client, db, admin_headers, facility, shelf, drug):
    # Arrange: writing off 6 of the 10 expired units leaves 4 at risk.
    await log(client, admin_headers, "WASTE", drug, 6, ago(minutes=1),
              batch_id=shelf.expired["batch_id"], waste_reason="EXPIRED")

    # Act
    rows = _by_batch(await view_rows(db, "vw_expiry_risk", facility))

    # Assert
    assert (rows["EXPIRED"]["on_hand"], rows["EXPIRED"]["at_risk_qty"]) == (4, 4)


async def test_be_view_06_item_without_usage_has_all_dated_stock_at_risk(
        client, db, admin_headers, facility):
    # Arrange
    reagent = await make_item(db, facility, "Reagent X", category="reagent")
    await receive(client, admin_headers, reagent, 9, "R", ago(hours=1), cost=300,
                  expiry=TODAY + timedelta(days=60))

    # Act
    rows = await view_rows(db, "vw_expiry_risk", facility, "item_id = :i", i=reagent.id)

    # Assert
    assert [(r["projected_use_before_expiry"], r["at_risk_qty"], r["at_risk_value_kobo"])
            for r in rows] == [(0, 9, 2_700)]


async def test_be_view_06_excludes_empty_negative_and_undated_batches(
        client, db, admin_headers, facility):
    # Arrange
    gauze = await make_item(db, facility, "Gauze", category="consumable")
    used_up = await receive(client, admin_headers, gauze, 3, "USED", ago(hours=5), cost=10,
                            expiry=TODAY + timedelta(days=10))
    await log(client, admin_headers, "USAGE", gauze, 3, ago(hours=4),
              batch_id=used_up["batch_id"])
    await log(client, admin_headers, "STOCK_IN", gauze, 5, ago(hours=3), batch_number="NOEXP",
              unit_cost_kobo=10)

    # Act
    rows = await view_rows(db, "vw_expiry_risk", facility, "item_id = :i", i=gauze.id)

    # Assert
    assert rows == []


async def test_be_view_06_tenancy(client, db, other_facility, shelf):
    # Arrange: all shelf stock belongs to the first facility.

    # Act
    rows = await view_rows(db, "vw_expiry_risk", other_facility)

    # Assert
    assert rows == []


# ---- BE-API-23 ---------------------------------------------------------------------------

async def test_be_api_23_expiry_risk_30_days_lists_expired_and_soon(client, viewer_headers,
                                                                   shelf, drug):
    # Arrange: see the shelf fixture.

    # Act
    body = await get_ok(client, viewer_headers, "/analytics/expiry-risk", days=30)

    # Assert
    assert body["days"] == 30
    assert [(r["batch_number"], r["at_risk_qty"], r["at_risk_value_kobo"]) for r in body["data"]] \
        == [("EXPIRED", 10, 500), ("SOON", 2, 200)]
    first = body["data"][0]
    assert first["item_id"] == str(drug.id)
    assert first["item_name"] == drug.name
    assert first["expiry_date"] == (TODAY - timedelta(days=5)).isoformat()
    assert first["on_hand"] == 10
    assert first["projected_use_before_expiry"] == 0
    assert body["total_at_risk_value_kobo"] == 700


async def test_be_api_23_expiry_risk_60_and_90_days_widen_the_window(client, viewer_headers,
                                                                    shelf):
    # Arrange: LATER expires in 35 days; OLD in 400.

    # Act
    sixty = await get_ok(client, viewer_headers, "/analytics/expiry-risk", days=60)
    ninety = await get_ok(client, viewer_headers, "/analytics/expiry-risk", days=90)

    # Assert
    assert [r["batch_number"] for r in sixty["data"]] == ["EXPIRED", "SOON", "LATER"]
    assert [r["batch_number"] for r in ninety["data"]] == ["EXPIRED", "SOON", "LATER"]


@pytest.mark.parametrize("days", ["45", "0", "abc"])
async def test_be_api_23_days_must_be_30_60_or_90(client, viewer_headers, days):
    # Arrange: nothing.

    # Act
    response = await client.get(f"/api/v1/analytics/expiry-risk?days={days}",
                                headers=viewer_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_be_api_23_tenancy(client, other_admin_headers, shelf):
    # Arrange: all shelf stock belongs to the first facility.

    # Act
    body = await get_ok(client, other_admin_headers, "/analytics/expiry-risk", days=90)

    # Assert
    assert body["data"] == []
    assert body["total_at_risk_value_kobo"] == 0


async def test_be_api_23_defaults_to_30_days(client, viewer_headers, shelf):
    # Arrange: see the shelf fixture.

    # Act
    body = await get_ok(client, viewer_headers, "/analytics/expiry-risk")

    # Assert
    assert body["days"] == 30


async def test_be_view_06_projection_window_ignores_weeks_older_than_8(
        client, db, admin_headers, facility):
    # Arrange: usage 9 weeks ago only.
    swab = await make_item(db, facility, "Swab", category="consumable")
    b = await receive(client, admin_headers, swab, 50, "S",
                      lagos_at(this_monday() - timedelta(weeks=10)), cost=1,
                      expiry=TODAY + timedelta(days=300))
    await log(client, admin_headers, "USAGE", swab, 20,
              lagos_at(this_monday() - timedelta(weeks=9)), batch_id=b["batch_id"])

    # Act
    rows = await view_rows(db, "vw_weekly_use_projection", facility, "item_id = :i", i=swab.id)

    # Assert
    assert [r["weekly_use"] for r in rows] == [0]
