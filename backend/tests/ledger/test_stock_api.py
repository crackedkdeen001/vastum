"""BE-API-14/15 stock endpoints and BE-VIEW-02 vw_stock_on_hand."""
from datetime import timedelta

from sqlalchemy import text

from tests.support.factories import make_item
from tests.support.ledger_helpers import event, lagos_today, post_ok, stock_in

SOON = lagos_today() + timedelta(days=20)
LATER = lagos_today() + timedelta(days=200)


async def _stock(client, headers, query=""):
    response = await client.get(f"/api/v1/stock{query}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def test_be_api_14_stock_lists_items_with_on_hand_value_and_expiry(client, admin_headers,
                                                                         viewer_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10, "SOON", expiry=SOON, cost=100)
    await stock_in(client, admin_headers, drug, 5, "LATE", expiry=LATER, cost=300)

    # Act
    body = await _stock(client, viewer_headers)

    # Assert
    row = body["data"][0]
    assert row["item_id"] == str(drug.id)
    assert row["name"] == drug.name
    assert row["on_hand"] == 15
    assert row["value_kobo"] == 10 * 100 + 5 * 300
    assert row["earliest_expiry"] == SOON.isoformat()


async def test_be_api_14_items_without_stock_are_included_with_zero(client, admin_headers,
                                                                    drug, consumable):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)

    # Act
    rows = {r["name"]: r for r in (await _stock(client, admin_headers))["data"]}

    # Assert
    assert rows[consumable.name]["on_hand"] == 0
    assert rows[consumable.name]["value_kobo"] == 0
    assert rows[consumable.name]["earliest_expiry"] is None


async def test_be_api_14_earliest_expiry_ignores_empty_batches(client, admin_headers, drug):
    # Arrange
    soon = await stock_in(client, admin_headers, drug, 3, "SOON", expiry=SOON)
    await stock_in(client, admin_headers, drug, 5, "LATE", expiry=LATER)
    await post_ok(client, admin_headers, event("USAGE", drug, 3, batch_id=soon["batch_id"]))

    # Act
    row = (await _stock(client, admin_headers, f"?item_id={drug.id}"))["data"][0]

    # Assert
    assert row["earliest_expiry"] == LATER.isoformat()


async def test_be_api_14_below_reorder_filter(client, db, admin_headers, facility):
    # Arrange
    low = await make_item(db, facility, "Low", category="consumable", reorder_level=10)
    ok = await make_item(db, facility, "Ok", category="consumable", reorder_level=10)
    await make_item(db, facility, "No level", category="consumable")
    await stock_in(client, admin_headers, low, 10, "L")      # == level counts as below
    await stock_in(client, admin_headers, ok, 11, "O")

    # Act
    body = await _stock(client, admin_headers, "?below_reorder=true")

    # Assert
    assert [r["name"] for r in body["data"]] == ["Low"]
    assert body["data"][0]["below_reorder"] is True


async def test_be_api_14_category_and_item_filters(client, admin_headers, drug, consumable):
    # Arrange / Act
    by_category = await _stock(client, admin_headers, "?category=consumable")
    by_item = await _stock(client, admin_headers, f"?item_id={drug.id}")

    # Assert
    assert [r["name"] for r in by_category["data"]] == [consumable.name]
    assert [r["name"] for r in by_item["data"]] == [drug.name]


async def test_be_api_14_department_filter_means_items_with_activity_there(client,
                                                                           admin_headers, drug,
                                                                           consumable,
                                                                           emergency):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    await stock_in(client, admin_headers, consumable, 10, "GL")
    await post_ok(client, admin_headers, event("USAGE", drug, 1, department_id=emergency))

    # Act
    body = await _stock(client, admin_headers, f"?department_id={emergency.id}")

    # Assert
    assert [r["name"] for r in body["data"]] == [drug.name]


async def test_be_api_14_stock_is_paginated(client, db, admin_headers, facility):
    # Arrange
    for name in ("A", "B", "C"):
        await make_item(db, facility, name, category="other")

    # Act
    first = await _stock(client, admin_headers, "?limit=2")
    second = await _stock(client, admin_headers, f"?limit=2&cursor={first['next_cursor']}")

    # Assert
    assert [r["name"] for r in first["data"]] == ["A", "B"]
    assert [r["name"] for r in second["data"]] == ["C"]
    assert second["next_cursor"] is None


async def test_be0_tenancy_stock_hides_other_facilities(client, other_admin_headers, drug):
    # Arrange / Act
    body = await _stock(client, other_admin_headers)

    # Assert
    assert body["data"] == []


# ---- batches (BE-API-15) ---------------------------------------------------

async def test_be_api_15_batches_with_stock_in_fefo_order(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 5, "LATE", expiry=LATER, cost=300)
    await stock_in(client, admin_headers, drug, 2, "SOON", expiry=SOON, cost=100)
    empty = await stock_in(client, admin_headers, drug, 1, "EMPTY", expiry=SOON)
    await post_ok(client, admin_headers, event("USAGE", drug, 1, batch_id=empty["batch_id"]))

    # Act
    response = await client.get(f"/api/v1/stock/{drug.id}/batches", headers=admin_headers)

    # Assert
    assert response.status_code == 200
    rows = response.json()["data"]
    assert [(r["batch_number"], r["on_hand"], r["unit_cost_kobo"]) for r in rows] == [
        ("SOON", 2, 100), ("LATE", 5, 300)]
    assert rows[0]["expiry_date"] == SOON.isoformat()


async def test_be_api_15_batches_are_paginated(client, admin_headers, drug):
    # Arrange
    for i, days in enumerate((10, 20, 30)):
        await stock_in(client, admin_headers, drug, 1, f"B{i}",
                       expiry=lagos_today() + timedelta(days=days))

    # Act
    url = f"/api/v1/stock/{drug.id}/batches"
    first = (await client.get(f"{url}?limit=2", headers=admin_headers)).json()
    second = (await client.get(f"{url}?limit=2&cursor={first['next_cursor']}",
                               headers=admin_headers)).json()

    # Assert
    assert [r["batch_number"] for r in first["data"]] == ["B0", "B1"]
    assert [r["batch_number"] for r in second["data"]] == ["B2"]
    assert second["next_cursor"] is None


async def test_be_api_15_batches_without_expiry_sort_after_dated_ones(client, admin_headers,
                                                                      db, facility):
    # Arrange
    item = await make_item(db, facility, "Mixed", category="consumable")
    await post_ok(client, admin_headers, event("STOCK_IN", item, 1, batch_number="NODATE",
                                               unit_cost_kobo=1))
    await stock_in(client, admin_headers, item, 1, "DATED", expiry=SOON)

    # Act
    rows = (await client.get(f"/api/v1/stock/{item.id}/batches?limit=1",
                             headers=admin_headers)).json()

    # Assert
    assert [r["batch_number"] for r in rows["data"]] == ["DATED"]
    second = (await client.get(f"/api/v1/stock/{item.id}/batches?limit=1&cursor="
                               f"{rows['next_cursor']}", headers=admin_headers)).json()
    assert [r["batch_number"] for r in second["data"]] == ["NODATE"]


async def test_be_api_15_unknown_or_foreign_item_is_not_found(client, admin_headers,
                                                              other_item):
    # Arrange / Act
    foreign = await client.get(f"/api/v1/stock/{other_item.id}/batches", headers=admin_headers)
    missing = await client.get("/api/v1/stock/00000000-0000-0000-0000-000000000000/batches",
                               headers=admin_headers)

    # Assert
    assert (foreign.status_code, missing.status_code) == (404, 404)


# ---- view (BE-VIEW-02) -----------------------------------------------------

async def test_be_view_02_stock_on_hand_view_has_value_and_days_to_expiry(client, db,
                                                                          admin_headers, drug):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 4, expiry=SOON, cost=250)

    # Act
    row = (await db.execute(text(
        "SELECT on_hand, value_kobo, days_to_expiry FROM vw_stock_on_hand WHERE batch_id = :b"),
        {"b": created["batch_id"]})).one()

    # Assert
    assert tuple(row) == (4, 1_000, 20)
