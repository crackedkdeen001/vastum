"""BE-API-05 invite with a one-time temporary password; BE-AUTH-03."""
from sqlalchemy import select

from app.models.user import User


def _invite(**overrides):
    return {"email": "nurse@example.com", "full_name": "Ngozi Nurse", "role": "logger",
            **overrides}


async def test_be_api_05_admin_invites_user_into_own_facility(client, db, admin_headers, facility):
    # Arrange
    payload = _invite()

    # Act
    response = await client.post("/api/v1/users/invite", json=payload, headers=admin_headers)

    # Assert
    assert response.status_code == 201
    body = response.json()
    assert body["user"]["role"] == "logger"
    assert body["user"]["facility_id"] == str(facility.id)
    assert len(body["temporary_password"]) >= 10
    stored = await db.scalar(select(User).where(User.email == "nurse@example.com"))
    assert body["temporary_password"] not in stored.password_hash


async def test_be_api_05_invited_user_can_log_in_with_temporary_password(client, admin_headers):
    # Arrange
    invite = (await client.post("/api/v1/users/invite", json=_invite(), headers=admin_headers)).json()

    # Act
    response = await client.post("/api/v1/auth/login", json={
        "email": "nurse@example.com", "password": invite["temporary_password"]})

    # Assert
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "logger"


async def test_be_api_05_each_invite_gets_a_different_temporary_password(client, admin_headers):
    # Arrange
    first = (await client.post("/api/v1/users/invite", json=_invite(), headers=admin_headers)).json()

    # Act
    second = (await client.post("/api/v1/users/invite", json=_invite(email="b@example.com"),
                         headers=admin_headers)).json()

    # Assert
    assert first["temporary_password"] != second["temporary_password"]


async def test_be_api_05_logger_cannot_invite(client, logger_headers):
    # Arrange
    payload = _invite()

    # Act
    response = await client.post("/api/v1/users/invite", json=payload, headers=logger_headers)

    # Assert
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


async def test_be_api_05_invite_existing_email_is_rejected(client, admin, admin_headers):
    # Arrange
    payload = _invite(email=admin.email.upper())

    # Act
    response = await client.post("/api/v1/users/invite", json=payload, headers=admin_headers)

    # Assert
    assert response.status_code == 409
    assert response.json()["error"]["details"]["field"] == "email"


async def test_be_api_05_invite_with_unknown_role_is_rejected(client, admin_headers):
    # Arrange
    payload = _invite(role="superuser")

    # Act
    response = await client.post("/api/v1/users/invite", json=payload, headers=admin_headers)

    # Assert
    assert response.status_code == 422
