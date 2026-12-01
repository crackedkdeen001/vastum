"""BE-API-41/42: the admin's user list and role / active changes, with the last-admin guard."""
import pytest

from tests.support.factories import DEFAULT_PASSWORD, headers_for, make_user


async def list_users(client, headers, **params):
    response = await client.get("/api/v1/users", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def patch_user(client, headers, user, **body):
    return await client.patch(f"/api/v1/users/{user.id}", json=body, headers=headers)


# ---- BE-API-41 list -----------------------------------------------------------------

async def test_be_api_41_lists_the_facility_users_by_name(client, db, facility, admin,
                                                          admin_headers, other_admin_headers):
    # Arrange
    zara = await make_user(db, facility, "viewer", full_name="Zara Bello")
    ada = await make_user(db, facility, "logger", full_name="Ada Obi", is_active=False)

    # Act
    body = await list_users(client, admin_headers)

    # Assert
    names = [u["full_name"] for u in body["data"]]
    assert names == sorted(names, key=str.lower)
    ids = {u["id"] for u in body["data"]}
    assert ids == {str(admin.id), str(zara.id), str(ada.id)}  # no other facility's users
    row = next(u for u in body["data"] if u["id"] == str(ada.id))
    assert row["is_active"] is False and row["role"] == "logger"
    assert "password_hash" not in row


async def test_be_api_41_filters_and_pages(client, db, facility, admin, admin_headers):
    # Arrange
    for n in range(3):
        await make_user(db, facility, "logger", full_name=f"Logger {n}")
    await make_user(db, facility, "viewer", full_name="Viewer off", is_active=False)

    # Act
    loggers = await list_users(client, admin_headers, role="logger")
    inactive = await list_users(client, admin_headers, is_active="false")
    page1 = await list_users(client, admin_headers, limit=2)
    page2 = await list_users(client, admin_headers, limit=2, cursor=page1["next_cursor"])

    # Assert
    assert {u["role"] for u in loggers["data"]} == {"logger"} and len(loggers["data"]) == 3
    assert [u["full_name"] for u in inactive["data"]] == ["Viewer off"]
    assert len(page1["data"]) == 2 and page1["next_cursor"]
    assert not {u["id"] for u in page1["data"]} & {u["id"] for u in page2["data"]}


async def test_be_api_41_only_admins_list_users(client, logger_headers, viewer_headers):
    # Act
    by_logger = await client.get("/api/v1/users", headers=logger_headers)
    by_viewer = await client.get("/api/v1/users", headers=viewer_headers)

    # Assert
    assert by_logger.status_code == 403 and by_viewer.status_code == 403


# ---- BE-API-42 role and active -----------------------------------------------------------

async def test_be_api_42_admin_changes_a_users_role(client, logger_user, admin_headers):
    # Act
    response = await patch_user(client, admin_headers, logger_user, role="viewer")

    # Assert
    assert response.status_code == 200, response.text
    assert response.json()["role"] == "viewer"
    refused = await client.post("/api/v1/departments", json={"name": "Ward"},
                                headers=headers_for(logger_user))
    assert refused.status_code == 403


async def test_be_api_42_promoting_to_admin_grants_admin_rights(client, logger_user,
                                                                admin_headers):
    # Act
    response = await patch_user(client, admin_headers, logger_user, role="admin")

    # Assert
    assert response.status_code == 200, response.text
    allowed = await client.get("/api/v1/users", headers=headers_for(logger_user))
    assert allowed.status_code == 200


async def test_be_api_42_deactivated_users_lose_access_at_once(client, logger_user,
                                                               logger_headers, admin_headers):
    # Act
    response = await patch_user(client, admin_headers, logger_user, is_active=False)

    # Assert
    assert response.status_code == 200 and response.json()["is_active"] is False
    me = await client.get("/api/v1/me", headers=logger_headers)
    login = await client.post("/api/v1/auth/login",
                              json={"email": logger_user.email, "password": DEFAULT_PASSWORD})
    assert me.status_code == 401 and login.status_code == 401


async def test_be_api_42_a_reactivated_user_can_log_in_again(client, db, facility,
                                                             admin_headers):
    # Arrange
    user = await make_user(db, facility, "logger", is_active=False)

    # Act
    response = await patch_user(client, admin_headers, user, is_active=True)

    # Assert
    assert response.status_code == 200, response.text
    login = await client.post("/api/v1/auth/login",
                              json={"email": user.email, "password": DEFAULT_PASSWORD})
    assert login.status_code == 200


@pytest.mark.parametrize("body", [{"role": "viewer"}, {"is_active": False},
                                  {"role": "logger", "is_active": True}])
async def test_be_api_42_the_last_active_admin_cannot_step_down(client, admin, admin_headers,
                                                                body):
    # Arrange: admin is the facility's only active admin

    # Act
    response = await patch_user(client, admin_headers, admin, **body)

    # Assert
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "LAST_ADMIN"


async def test_be_api_42_with_two_admins_one_may_step_down_but_not_both(client, db, facility,
                                                                        admin, admin_headers):
    # Arrange
    second = await make_user(db, facility, "admin")

    # Act
    first_change = await patch_user(client, admin_headers, second, role="logger")
    second_change = await patch_user(client, admin_headers, admin, is_active=False)

    # Assert
    assert first_change.status_code == 200
    assert second_change.status_code == 409


async def test_be_api_42_inactive_admins_do_not_count(client, db, facility, admin,
                                                      admin_headers):
    # Arrange
    await make_user(db, facility, "admin", is_active=False)

    # Act
    response = await patch_user(client, admin_headers, admin, role="logger")

    # Assert
    assert response.status_code == 409


async def test_be_api_42_users_of_other_facilities_are_not_found(client, db, other_facility,
                                                                 admin_headers):
    # Arrange
    stranger = await make_user(db, other_facility, "logger")

    # Act
    response = await patch_user(client, admin_headers, stranger, role="viewer")

    # Assert
    assert response.status_code == 404


@pytest.mark.parametrize("body", [{}, {"role": "owner"}, {"role": None},
                                  {"is_active": None}, {"email": "x@example.com"}])
async def test_be_api_42_invalid_changes_are_refused(client, logger_user, admin_headers, body):
    # Act
    response = await client.patch(f"/api/v1/users/{logger_user.id}", json=body,
                                  headers=admin_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_be_api_42_only_admins_change_users(client, logger_user, viewer, logger_headers):
    # Act
    response = await patch_user(client, logger_headers, viewer, role="logger")

    # Assert
    assert response.status_code == 403
