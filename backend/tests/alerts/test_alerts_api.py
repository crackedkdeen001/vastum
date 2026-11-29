"""BE-API-37/38: admin alert list and mark-as-read (BE-DM-11)."""
from tests.support.factories import make_item
from tests.support.sync_helpers import make_conflict


async def _alerts(client, headers, query=""):
    response = await client.get(f"/api/v1/alerts{query}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def test_be_api_37_admin_lists_alerts_newest_first(client, db, admin_headers, facility,
                                                         drug):
    # Arrange
    other = await make_item(db, facility, "Amoxicillin", category="drug")
    await make_conflict(client, admin_headers, drug, "A")
    await make_conflict(client, admin_headers, other, "B")

    # Act
    body = await _alerts(client, admin_headers)

    # Assert
    assert [a["item_id"] for a in body["data"]] == [str(other.id), str(drug.id)]
    first = body["data"][0]
    assert (first["type"], first["is_read"]) == ("STOCK_CONFLICT", False)
    assert first["message"] and first["created_at"]
    assert body["next_cursor"] is None


async def test_be_api_38_mark_alert_read_and_filter(client, admin_headers, drug):
    # Arrange
    await make_conflict(client, admin_headers, drug)
    alert = (await _alerts(client, admin_headers))["data"][0]

    # Act
    response = await client.patch(f"/api/v1/alerts/{alert['id']}", json={"is_read": True},
                                  headers=admin_headers)

    # Assert
    assert response.status_code == 200 and response.json()["is_read"] is True
    assert (await _alerts(client, admin_headers, "?is_read=false"))["data"] == []
    assert len((await _alerts(client, admin_headers, "?is_read=true"))["data"]) == 1
    assert len((await _alerts(client, admin_headers, "?type=STOCK_CONFLICT"))["data"]) == 1
    assert (await _alerts(client, admin_headers, "?type=LOW_STOCK"))["data"] == []


async def test_be_api_37_alerts_are_admin_only(client, admin_headers, logger_headers,
                                               viewer_headers, drug):
    # Arrange
    await make_conflict(client, admin_headers, drug)
    alert = (await _alerts(client, admin_headers))["data"][0]

    # Act
    responses = [
        await client.get("/api/v1/alerts", headers=logger_headers),
        await client.get("/api/v1/alerts", headers=viewer_headers),
        await client.patch(f"/api/v1/alerts/{alert['id']}", json={"is_read": True},
                           headers=logger_headers),
    ]

    # Assert
    assert [r.status_code for r in responses] == [403, 403, 403]


async def test_be0_tenancy_alerts_of_other_facilities_are_hidden(client, admin_headers,
                                                                 other_admin_headers, drug):
    # Arrange
    await make_conflict(client, admin_headers, drug)
    alert = (await _alerts(client, admin_headers))["data"][0]

    # Act
    listed = await _alerts(client, other_admin_headers)
    patched = await client.patch(f"/api/v1/alerts/{alert['id']}", json={"is_read": True},
                                 headers=other_admin_headers)

    # Assert
    assert listed["data"] == []
    assert patched.status_code == 404


async def test_be_api_37_alerts_are_paginated(client, db, admin_headers, facility):
    # Arrange
    for name in ("A1", "A2", "A3"):
        await make_conflict(client, admin_headers, await make_item(db, facility, name), name)

    # Act
    first = await _alerts(client, admin_headers, "?limit=2")
    second = await _alerts(client, admin_headers, f"?limit=2&cursor={first['next_cursor']}")

    # Assert
    assert len(first["data"]) == 2 and len(second["data"]) == 1
    assert second["next_cursor"] is None
