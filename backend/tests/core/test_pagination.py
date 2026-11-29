"""BE-0 cursor pagination: ?limit=&cursor=, response has next_cursor or null."""
import pytest


@pytest.fixture
async def five_departments(client, admin_headers):
    names = ["Emergency", "Maternity", "Male Ward", "Pharmacy", "Theatre"]
    for name in names:
        await client.post("/api/v1/departments", json={"name": name}, headers=admin_headers)
    return names


async def test_be0_cursor_pages_through_all_rows_without_overlap(client, admin_headers,
                                                           five_departments):
    # Arrange
    seen, cursor, pages = [], None, 0

    # Act
    while True:
        url = "/api/v1/departments?limit=2" + (f"&cursor={cursor}" if cursor else "")
        body = (await client.get(url, headers=admin_headers)).json()
        seen += [r["name"] for r in body["data"]]
        pages += 1
        cursor = body["next_cursor"]
        if cursor is None:
            break

    # Assert
    assert pages == 3
    assert seen == sorted(five_departments, key=str.lower)


async def test_be0_tampered_cursor_is_a_validation_error(client, admin_headers, five_departments):
    # Arrange
    url = "/api/v1/departments?limit=2&cursor=not-a-real-cursor"

    # Act
    response = await client.get(url, headers=admin_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("limit", [0, 201])
async def test_be0_limit_out_of_range_is_rejected(client, admin_headers, limit):
    # Arrange
    url = f"/api/v1/departments?limit={limit}"

    # Act
    response = await client.get(url, headers=admin_headers)

    # Assert
    assert response.status_code == 422


async def test_be0_default_limit_is_50(client, db, admin_headers, facility):
    # Arrange
    from app.models.catalogue import Department
    db.add_all([Department(facility_id=facility.id, name=f"Dept {i:03}") for i in range(55)])
    await db.flush()

    # Act
    body = (await client.get("/api/v1/departments", headers=admin_headers)).json()

    # Assert
    assert len(body["data"]) == 50
    assert body["next_cursor"] is not None
