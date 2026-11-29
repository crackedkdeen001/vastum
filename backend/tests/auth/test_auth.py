"""BE-AUTH-01..03, BE-API-01..04."""
from datetime import timedelta

import jwt
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import create_access_token
from app.models.facility import Facility
from app.models.user import User
from tests.support.factories import DEFAULT_PASSWORD, make_user

REGISTER = {
    "facility_name": "Demo General Hospital, Lagos",
    "full_name": "Ada Admin",
    "email": "Ada@Example.com",
    "password": "s3cure-password",
}


def _decode(token: str) -> dict:
    return jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])


# ---- register --------------------------------------------------------------

async def test_be_api_01_register_creates_facility_and_admin_with_tokens(client, db):
    # Arrange
    payload = dict(REGISTER)

    # Act
    response = await client.post("/api/v1/auth/register", json=payload)

    # Assert
    assert response.status_code == 201
    body = response.json()
    assert body["user"]["role"] == "admin"                      # BE-AUTH-03
    assert body["user"]["email"] == "ada@example.com"           # stored lower-case
    assert body["facility"]["name"] == payload["facility_name"]
    assert body["facility"]["timezone"] == "Africa/Lagos"       # BE-DM-01 defaults
    assert body["facility"]["currency"] == "NGN"
    assert body["access_token"] and body["refresh_token"]
    assert "password_hash" not in body["user"]
    facility = await db.scalar(select(Facility).where(Facility.id == body["facility"]["id"]))
    assert facility is not None


async def test_be_api_01_register_duplicate_email_case_insensitive_is_rejected(client):
    # Arrange
    await client.post("/api/v1/auth/register", json=REGISTER)
    again = dict(REGISTER, email="ADA@example.com", facility_name="Another")

    # Act
    response = await client.post("/api/v1/auth/register", json=again)

    # Assert
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert response.json()["error"]["details"]["field"] == "email"


async def test_be_api_01_register_short_password_is_rejected(client):
    # Arrange
    payload = dict(REGISTER, password="short")

    # Act
    response = await client.post("/api/v1/auth/register", json=payload)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_be_auth_01_password_is_stored_as_slow_salted_hash(client, db):
    # Arrange
    await client.post("/api/v1/auth/register", json=REGISTER)

    # Act
    user = await db.scalar(select(User).where(User.email == "ada@example.com"))

    # Assert
    assert user.password_hash.startswith("$argon2id$")
    assert REGISTER["password"] not in user.password_hash


# ---- login -----------------------------------------------------------------

async def test_be_api_02_login_returns_user_and_tokens(client, admin):
    # Arrange
    creds = {"email": admin.email.upper(), "password": DEFAULT_PASSWORD}

    # Act
    response = await client.post("/api/v1/auth/login", json=creds)

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["id"] == str(admin.id)
    assert body["access_token"] and body["refresh_token"]


async def test_be_api_02_login_wrong_password_is_unauthorised(client, admin):
    # Arrange
    creds = {"email": admin.email, "password": "wrong-password"}

    # Act
    response = await client.post("/api/v1/auth/login", json=creds)

    # Assert
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORISED"


async def test_be_api_02_login_unknown_email_is_unauthorised(client):
    # Arrange
    creds = {"email": "nobody@example.com", "password": DEFAULT_PASSWORD}

    # Act
    response = await client.post("/api/v1/auth/login", json=creds)

    # Assert
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORISED"


async def test_be_api_02_login_inactive_user_is_unauthorised(client, db, facility):
    # Arrange
    user = await make_user(db, facility, "logger", is_active=False)
    creds = {"email": user.email, "password": DEFAULT_PASSWORD}

    # Act
    response = await client.post("/api/v1/auth/login", json=creds)

    # Assert
    assert response.status_code == 401


async def test_be_auth_01_token_lifetimes_are_15_minutes_and_30_days(client, admin):
    # Arrange
    creds = {"email": admin.email, "password": DEFAULT_PASSWORD}

    # Act
    body = (await client.post("/api/v1/auth/login", json=creds)).json()

    # Assert
    access, refresh = _decode(body["access_token"]), _decode(body["refresh_token"])
    assert access["typ"] == "access" and refresh["typ"] == "refresh"
    assert access["exp"] - access["iat"] == 15 * 60
    assert refresh["exp"] - refresh["iat"] == 30 * 24 * 3600
    assert access["sub"] == str(admin.id)


# ---- refresh ---------------------------------------------------------------

async def test_be_api_03_refresh_returns_working_access_token(client, admin):
    # Arrange
    tokens = (await client.post("/api/v1/auth/login",
                         json={"email": admin.email, "password": DEFAULT_PASSWORD})).json()

    # Act
    response = await client.post("/api/v1/auth/refresh",
                           json={"refresh_token": tokens["refresh_token"]})

    # Assert
    assert response.status_code == 200
    new_access = response.json()["access_token"]
    me = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {new_access}"})
    assert me.status_code == 200


async def test_be_api_03_refresh_rejects_an_access_token(client, admin):
    # Arrange
    access = create_access_token(admin)

    # Act
    response = await client.post("/api/v1/auth/refresh", json={"refresh_token": access})

    # Assert
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORISED"


async def test_be_api_03_refresh_rejects_garbage(client):
    # Arrange
    payload = {"refresh_token": "not-a-jwt"}

    # Act
    response = await client.post("/api/v1/auth/refresh", json=payload)

    # Assert
    assert response.status_code == 401


async def test_be_api_03_refresh_for_deactivated_user_is_rejected(client, db, admin):
    # Arrange
    tokens = (await client.post("/api/v1/auth/login",
                         json={"email": admin.email, "password": DEFAULT_PASSWORD})).json()
    admin.is_active = False
    await db.flush()

    # Act
    response = await client.post("/api/v1/auth/refresh",
                           json={"refresh_token": tokens["refresh_token"]})

    # Assert
    assert response.status_code == 401


# ---- bearer auth / me ------------------------------------------------------

async def test_be_api_04_me_returns_user_with_role_and_facility(client, admin, admin_headers, facility):
    # Arrange
    url = "/api/v1/me"

    # Act
    response = await client.get(url, headers=admin_headers)

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(admin.id)
    assert body["role"] == "admin"
    assert body["facility"]["id"] == str(facility.id)
    assert "password_hash" not in body


async def test_be_auth_missing_token_is_unauthorised(client):
    # Arrange
    url = "/api/v1/me"

    # Act
    response = await client.get(url)

    # Assert
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORISED"


async def test_be_auth_expired_access_token_is_unauthorised(client, admin):
    # Arrange
    token = create_access_token(admin, lifetime=timedelta(seconds=-1))

    # Act
    response = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})

    # Assert
    assert response.status_code == 401


async def test_be_auth_refresh_token_cannot_be_used_as_bearer(client, admin):
    # Arrange
    tokens = (await client.post("/api/v1/auth/login",
                         json={"email": admin.email, "password": DEFAULT_PASSWORD})).json()

    # Act
    response = await client.get("/api/v1/me",
                          headers={"Authorization": f"Bearer {tokens['refresh_token']}"})

    # Assert
    assert response.status_code == 401


async def test_be_auth_token_of_deactivated_user_is_unauthorised(client, db, admin, admin_headers):
    # Arrange
    admin.is_active = False
    await db.flush()

    # Act
    response = await client.get("/api/v1/me", headers=admin_headers)

    # Assert
    assert response.status_code == 401
