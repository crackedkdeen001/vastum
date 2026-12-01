"""BE-API-21 /analytics/waste and BE-API-22 /analytics/trend (from the March scenario)."""
from datetime import date

import pytest

from tests.analytics.conftest import MARCH_1, MARCH_31
from tests.support.analytics_helpers import get_ok, lagos_at, log, receive

MARCH = {"from": MARCH_1.isoformat(), "to": MARCH_31.isoformat()}
SPRING = {"from": "2024-03-01", "to": "2024-04-30"}


async def _waste(client, headers, group_by, period=MARCH):
    return await get_ok(client, headers, "/analytics/waste", group_by=group_by, **period)


# ---- BE-API-21 ---------------------------------------------------------------------------

async def test_be_api_21_waste_by_item_sorted_largest_first(client, viewer_headers, march,
                                                           drug, consumable):
    # Arrange: March waste is gloves 3 × 1,000 and drug 5 × 200.

    # Act
    body = await _waste(client, viewer_headers, "item")

    # Assert
    assert body["group_by"] == "item"
    assert body["data"] == [
        {"key": str(consumable.id), "label": consumable.name, "quantity": 3, "value_kobo": 3_000},
        {"key": str(drug.id), "label": drug.name, "quantity": 5, "value_kobo": 1_000},
    ]


async def test_be_api_21_waste_by_category(client, viewer_headers, march):
    # Arrange: see the march fixture.

    # Act
    body = await _waste(client, viewer_headers, "category")

    # Assert
    assert [(r["key"], r["label"], r["quantity"], r["value_kobo"]) for r in body["data"]] == [
        ("consumable", "Consumable", 3, 3_000), ("drug", "Drug", 5, 1_000)]


async def test_be_api_21_waste_by_department_including_none(client, admin_headers,
                                                           viewer_headers, march, consumable,
                                                           emergency, pharmacy):
    # Arrange: one more waste with no department.
    await log(client, admin_headers, "WASTE", consumable, 1, lagos_at(date(2024, 3, 9)),
              waste_reason="LOST")

    # Act
    body = await _waste(client, viewer_headers, "department")

    # Assert
    assert [(r["key"], r["label"], r["value_kobo"]) for r in body["data"]] == [
        (str(pharmacy.id), pharmacy.name, 3_000),
        (str(emergency.id), emergency.name, 1_000),
        (None, "No department", 1_000),
    ]


async def test_be_api_21_waste_by_reason(client, viewer_headers, march):
    # Arrange: see the march fixture.

    # Act
    body = await _waste(client, viewer_headers, "reason")

    # Assert
    assert [(r["key"], r["label"], r["quantity"], r["value_kobo"]) for r in body["data"]] == [
        ("DAMAGED", "Damaged", 3, 3_000), ("EXPIRED", "Expired", 5, 1_000)]


async def test_be_api_21_waste_by_month_is_chronological(client, viewer_headers, march):
    # Arrange: March 4,000 (8 units), April 400 (2 units).

    # Act
    body = await _waste(client, viewer_headers, "month", SPRING)

    # Assert
    assert [(r["key"], r["label"], r["quantity"], r["value_kobo"]) for r in body["data"]] == [
        ("2024-03", "Mar 2024", 8, 4_000), ("2024-04", "Apr 2024", 2, 400)]


async def test_be_api_21_empty_period_returns_no_rows(client, viewer_headers, march):
    # Arrange: nothing wasted in 2019.

    # Act
    body = await _waste(client, viewer_headers, "item", {"from": "2019-01-01", "to": "2019-12-31"})

    # Assert
    assert body["data"] == []


async def test_be_api_21_tenancy(client, other_admin_headers, march):
    # Arrange: all March waste belongs to the first facility.

    # Act
    body = await _waste(client, other_admin_headers, "reason")

    # Assert
    assert body["data"] == []


@pytest.mark.parametrize("query", ["group_by=supplier&from=2024-03-01&to=2024-03-31",
                                   "from=2024-03-01&to=2024-03-31",
                                   "group_by=item&from=2024-04-01&to=2024-03-01"])
async def test_be_api_21_invalid_query_is_a_validation_error(client, viewer_headers, query):
    # Arrange: nothing.

    # Act
    response = await client.get(f"/api/v1/analytics/waste?{query}", headers=viewer_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


# ---- BE-API-22 ---------------------------------------------------------------------------

async def test_be_api_22_monthly_trend_has_spend_and_waste(client, viewer_headers, march):
    # Arrange: see the march fixture.

    # Act
    body = await get_ok(client, viewer_headers, "/analytics/trend", interval="month", **SPRING)

    # Assert
    assert body["interval"] == "month"
    assert body["data"] == [
        {"period": "2024-03-01", "spend_kobo": 70_000, "waste_value_kobo": 4_000},
        {"period": "2024-04-01", "spend_kobo": 2_000, "waste_value_kobo": 400},
    ]


async def test_be_api_22_weekly_trend_fills_empty_weeks_with_zeros(client, viewer_headers,
                                                                  march):
    # Arrange: 2024-03-01 is a Friday, so its week starts Monday 26 Feb. Events fall in the
    # weeks of 26 Feb (stock-ins 1–2 Mar) and 4 Mar (usage and waste 5–8 Mar).

    # Act
    body = await get_ok(client, viewer_headers, "/analytics/trend", interval="week",
                        **{"from": "2024-03-01", "to": "2024-03-20"})

    # Assert
    assert body["data"] == [
        {"period": "2024-02-26", "spend_kobo": 70_000, "waste_value_kobo": 0},
        {"period": "2024-03-04", "spend_kobo": 0, "waste_value_kobo": 4_000},
        {"period": "2024-03-11", "spend_kobo": 0, "waste_value_kobo": 0},
        {"period": "2024-03-18", "spend_kobo": 0, "waste_value_kobo": 0},
    ]


async def test_be_api_22_trend_only_counts_inside_the_period(client, admin_headers,
                                                            viewer_headers, consumable):
    # Arrange: a stock-in on 29 Feb shares the week of 26 Feb but is before the period.
    await receive(client, admin_headers, consumable, 1, "FEB", lagos_at(date(2024, 2, 29)),
                  cost=999)
    await receive(client, admin_headers, consumable, 1, "MAR", lagos_at(date(2024, 3, 1)),
                  cost=111)

    # Act
    body = await get_ok(client, viewer_headers, "/analytics/trend", interval="week",
                        **{"from": "2024-03-01", "to": "2024-03-03"})

    # Assert
    assert body["data"] == [{"period": "2024-02-26", "spend_kobo": 111, "waste_value_kobo": 0}]


async def test_be_api_22_trend_sum_equals_summary_totals(client, viewer_headers, march):
    # Arrange: see the march fixture.

    # Act
    trend = await get_ok(client, viewer_headers, "/analytics/trend", interval="week", **SPRING)
    total = await get_ok(client, viewer_headers, "/analytics/summary", **SPRING)

    # Assert
    assert sum(r["spend_kobo"] for r in trend["data"]) == total["total_spend_kobo"]
    assert sum(r["waste_value_kobo"] for r in trend["data"]) == total["waste_value_kobo"]


async def test_be_api_22_empty_period_returns_zero_rows(client, viewer_headers):
    # Arrange: nothing logged.

    # Act
    body = await get_ok(client, viewer_headers, "/analytics/trend", interval="month",
                        **{"from": "2019-01-15", "to": "2019-03-01"})

    # Assert
    assert body["data"] == [
        {"period": "2019-01-01", "spend_kobo": 0, "waste_value_kobo": 0},
        {"period": "2019-02-01", "spend_kobo": 0, "waste_value_kobo": 0},
        {"period": "2019-03-01", "spend_kobo": 0, "waste_value_kobo": 0},
    ]


@pytest.mark.parametrize("query", ["interval=day&from=2024-03-01&to=2024-03-31",
                                   "interval=week&from=2024-03-31&to=2024-03-01",
                                   "from=2024-03-01&to=2024-03-31"])
async def test_be_api_22_invalid_query_is_a_validation_error(client, viewer_headers, query):
    # Arrange: nothing.

    # Act
    response = await client.get(f"/api/v1/analytics/trend?{query}", headers=viewer_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_be_api_22_tenancy(client, other_admin_headers, march):
    # Arrange: all March events belong to the first facility.

    # Act
    body = await get_ok(client, other_admin_headers, "/analytics/trend", interval="month",
                        **MARCH)

    # Assert
    assert body["data"] == [{"period": "2024-03-01", "spend_kobo": 0, "waste_value_kobo": 0}]


async def test_regression_trend_month_ending_in_december_9999_does_not_crash(client,
                                                                            viewer_headers):
    # Arrange: the month after December 9999 is past the last date Python can represent.

    # Act
    response = await client.get("/api/v1/analytics/trend?interval=month"
                                "&from=9999-11-15&to=9999-12-31", headers=viewer_headers)

    # Assert
    assert response.status_code == 200, response.text
    assert [r["period"] for r in response.json()["data"]] == ["9999-11-01", "9999-12-01"]


async def test_regression_trend_refuses_ranges_with_too_many_periods(client, viewer_headers):
    # Arrange: weekly buckets from year 1 to 9999 would be over half a million rows.

    # Act
    response = await client.get("/api/v1/analytics/trend?interval=week"
                                "&from=0001-01-01&to=9999-12-31", headers=viewer_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
