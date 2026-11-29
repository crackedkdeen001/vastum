"""BE-API-06..08 departments, items, suppliers; BE-DM-02/04/05/12; BE-SYNC-04; BE-0 tenancy."""
import pytest
from sqlalchemy import text

RESOURCES = {
    "departments": {"name": "Emergency"},
    "items": {"name": "Syringe 5 ml", "category": "consumable", "base_unit": "piece"},
    "suppliers": {"name": "MedSupply Ltd", "phone": "+2348000000000"},
}
TABLES = {"departments": "department", "items": "item", "suppliers": "supplier"}

resource = pytest.mark.parametrize("res", list(RESOURCES))


async def _create(client, headers, res, **overrides):
    response = await client.post(f"/api/v1/{res}", json={**RESOURCES[res], **overrides},
                           headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


# ---- create / list / patch -------------------------------------------------

@resource
async def test_be_api_06_08_admin_creates_row_with_version_1(client, admin_headers, facility, res):
    # Arrange
    payload = RESOURCES[res]

    # Act
    response = await client.post(f"/api/v1/{res}", json=payload, headers=admin_headers)

    # Assert
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == payload["name"]
    assert body["version"] == 1
    assert body["is_active"] is True
    assert body["facility_id"] == str(facility.id)


@resource
async def test_be_api_06_08_any_role_lists_rows(client, admin_headers, viewer_headers, res):
    # Arrange
    created = await _create(client, admin_headers, res)

    # Act
    response = await client.get(f"/api/v1/{res}", headers=viewer_headers)

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert [r["id"] for r in body["data"]] == [created["id"]]
    assert body["next_cursor"] is None


@resource
async def test_be_api_06_08_patch_updates_and_bumps_version(client, admin_headers, res):
    # Arrange
    row = await _create(client, admin_headers, res)

    # Act
    response = await client.patch(f"/api/v1/{res}/{row['id']}",
                            json={"name": "Renamed", "version": 1}, headers=admin_headers)

    # Assert
    assert response.status_code == 200
    assert response.json()["name"] == "Renamed"
    assert response.json()["version"] == 2


@resource
async def test_be_sync_04_patch_with_stale_version_returns_current_record(client, admin_headers, res):
    # Arrange
    row = await _create(client, admin_headers, res)
    await client.patch(f"/api/v1/{res}/{row['id']}", json={"name": "First edit", "version": 1},
                 headers=admin_headers)

    # Act
    response = await client.patch(f"/api/v1/{res}/{row['id']}",
                            json={"name": "Offline edit", "version": 1}, headers=admin_headers)

    # Assert
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "STALE_VERSION"
    assert error["details"]["current"]["name"] == "First edit"
    assert error["details"]["current"]["version"] == 2


@resource
async def test_be_sync_04_patch_without_version_is_last_write_wins(client, admin_headers, res):
    # Arrange
    row = await _create(client, admin_headers, res)

    # Act
    response = await client.patch(f"/api/v1/{res}/{row['id']}", json={"name": "No version"},
                            headers=admin_headers)

    # Assert
    assert response.status_code == 200
    assert response.json()["version"] == 2


@resource
async def test_be0_soft_delete_keeps_row_with_is_active_false(client, admin_headers, res):
    # Arrange
    row = await _create(client, admin_headers, res)

    # Act
    await client.patch(f"/api/v1/{res}/{row['id']}", json={"is_active": False}, headers=admin_headers)
    listed = (await client.get(f"/api/v1/{res}", headers=admin_headers)).json()["data"]

    # Assert
    assert [(r["id"], r["is_active"]) for r in listed] == [(row["id"], False)]


@resource
async def test_be_dm_12_sync_seq_increases_on_every_write(client, db, admin_headers, res):
    # Arrange
    row = await _create(client, admin_headers, res)
    seq_sql = text(f"SELECT sync_seq FROM {TABLES[res]} WHERE id = :id")
    before = (await db.execute(seq_sql, {"id": row["id"]})).scalar_one()

    # Act
    await client.patch(f"/api/v1/{res}/{row['id']}", json={"name": "Bump"}, headers=admin_headers)
    after = (await db.execute(seq_sql, {"id": row["id"]})).scalar_one()

    # Assert
    assert before is not None
    assert after > before


@resource
async def test_be_api_06_08_duplicate_name_is_rejected_case_insensitively(client, admin_headers, res):
    # Arrange
    await _create(client, admin_headers, res)
    payload = {**RESOURCES[res], "name": RESOURCES[res]["name"].upper()}

    # Act
    response = await client.post(f"/api/v1/{res}", json=payload, headers=admin_headers)

    # Assert
    assert response.status_code == 409
    assert response.json()["error"]["details"]["field"] == "name"


@resource
async def test_be_api_06_08_patch_unknown_id_is_not_found(client, admin_headers, res):
    # Arrange
    missing = "00000000-0000-0000-0000-000000000000"

    # Act
    response = await client.patch(f"/api/v1/{res}/{missing}", json={"name": "x"},
                            headers=admin_headers)

    # Assert
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


# ---- tenancy (BE-0) --------------------------------------------------------

@resource
async def test_be0_tenancy_other_facility_rows_are_invisible(client, admin_headers,
                                                       other_admin_headers, res):
    # Arrange
    row = await _create(client, other_admin_headers, res)

    # Act
    listed = (await client.get(f"/api/v1/{res}", headers=admin_headers)).json()["data"]
    patched = await client.patch(f"/api/v1/{res}/{row['id']}", json={"name": "hijack"},
                           headers=admin_headers)

    # Assert
    assert listed == []
    assert patched.status_code == 404


@resource
async def test_be0_tenancy_same_name_allowed_in_different_facilities(client, admin_headers,
                                                               other_admin_headers, res):
    # Arrange
    await _create(client, other_admin_headers, res)

    # Act
    response = await client.post(f"/api/v1/{res}", json=RESOURCES[res], headers=admin_headers)

    # Assert
    assert response.status_code == 201


# ---- permissions -----------------------------------------------------------

@resource
@pytest.mark.parametrize("who", ["logger", "viewer"])
async def test_be_auth_only_admin_writes_catalogue(client, admin_headers, logger_headers,
                                                   viewer_headers, res, who):
    # Arrange
    headers = {"logger": logger_headers, "viewer": viewer_headers}[who]
    row = await _create(client, admin_headers, res)

    # Act
    created = await client.post(f"/api/v1/{res}", json={**RESOURCES[res], "name": "New"},
                                headers=headers)
    patched = await client.patch(f"/api/v1/{res}/{row['id']}", json={"name": "x"},
                                 headers=headers)

    # Assert
    assert created.status_code == 403
    assert patched.status_code == 403
    assert created.json()["error"]["code"] == "FORBIDDEN"


# ---- item specifics (BE-DM-04, BE-API-07) ---------------------------------

async def test_be_dm_04_item_defaults(client, admin_headers):
    # Arrange
    payload = RESOURCES["items"]

    # Act
    body = (await client.post("/api/v1/items", json=payload, headers=admin_headers)).json()

    # Assert
    assert body["lead_time_days"] == 7
    assert body["pack_size"] is None
    assert body["reorder_level"] is None


async def test_be_dm_04_item_full_fields_round_trip(client, admin_headers):
    # Arrange
    payload = {"name": "Ceftriaxone 1 g", "category": "drug", "base_unit": "vial",
               "pack_size": 10, "reorder_level": 50, "lead_time_days": 14,
               "shelf_life_days": 730, "waste_weight_grams": 12.5}

    # Act
    body = (await client.post("/api/v1/items", json=payload, headers=admin_headers)).json()

    # Assert
    for key, value in payload.items():
        assert body[key] == value


@pytest.mark.parametrize("bad", [
    {"category": "snacks"},
    {"base_unit": None},
    {"pack_size": 0},
    {"lead_time_days": -1},
])
async def test_be_dm_04_item_invalid_fields_are_rejected(client, admin_headers, bad):
    # Arrange
    payload = {**RESOURCES["items"], **bad}

    # Act
    response = await client.post("/api/v1/items", json=payload, headers=admin_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_be_api_07_item_search_is_case_insensitive_substring(client, admin_headers):
    # Arrange
    await _create(client, admin_headers, "items", name="Syringe 5 ml")
    await _create(client, admin_headers, "items", name="Gloves (M)")

    # Act
    body = (await client.get("/api/v1/items?search=SYRIN", headers=admin_headers)).json()

    # Assert
    assert [r["name"] for r in body["data"]] == ["Syringe 5 ml"]


async def test_be_api_07_item_category_filter(client, admin_headers):
    # Arrange
    await _create(client, admin_headers, "items", name="Syringe 5 ml")
    await _create(client, admin_headers, "items", name="Amoxicillin", category="drug")

    # Act
    body = (await client.get("/api/v1/items?category=drug", headers=admin_headers)).json()

    # Assert
    assert [r["name"] for r in body["data"]] == ["Amoxicillin"]


async def test_be_api_07_item_search_treats_wildcards_literally(client, admin_headers):
    # Arrange
    await _create(client, admin_headers, "items", name="Gauze 10%")
    await _create(client, admin_headers, "items", name="Gauze plain")

    # Act
    body = (await client.get("/api/v1/items?search=10%25", headers=admin_headers)).json()

    # Assert
    assert [r["name"] for r in body["data"]] == ["Gauze 10%"]


# ---- regressions -----------------------------------------------------------

@resource
async def test_regression_patch_with_only_is_active_does_not_require_name(client, admin_headers, res):
    # Bug: PATCH schemas reused a Field without a default, making `name` required.
    # Arrange
    row = await _create(client, admin_headers, res)

    # Act
    response = await client.patch(f"/api/v1/{res}/{row['id']}", json={"is_active": False},
                            headers=admin_headers)

    # Assert
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert response.json()["name"] == row["name"]


@resource
async def test_regression_patch_null_for_required_field_is_validation_error(client, admin_headers,
                                                                      res):
    # Arrange
    row = await _create(client, admin_headers, res)

    # Act
    response = await client.patch(f"/api/v1/{res}/{row['id']}", json={"name": None},
                            headers=admin_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
