"""BE-AUTH-01 password policy: 8+ characters with an uppercase letter, a lowercase
letter, a number and a special character. Enforced wherever a password is set
(register, accept-invite); never on login."""
import pytest

from tests.support.invite_helpers import invited_token

STRONG = "Str0ng!pass"
WEAK = [
    ("Sh0rt!x", ["at least 8 characters"]),
    ("lower0nly!", ["an uppercase letter"]),
    ("UPPER0NLY!", ["a lowercase letter"]),
    ("NoDigits!here", ["a number"]),
    ("NoSpecial1here", ["a special character"]),
    ("alllowercase", ["an uppercase letter", "a number", "a special character"]),
]


def _register(password: str) -> dict:
    return {"facility_name": "Policy Hospital", "full_name": "Ada Admin",
            "email": "policy@example.com", "password": password}


def _password_error(response) -> str:
    fields = response.json()["error"]["details"]["fields"]
    messages = [f["message"] for f in fields if f["field"] == "password"]
    assert len(messages) == 1, fields
    return messages[0]


@pytest.mark.parametrize("password, missing", WEAK)
async def test_be_auth_01_register_rejects_weak_password(client, password, missing):
    # Arrange
    payload = _register(password)

    # Act
    response = await client.post("/api/v1/auth/register", json=payload)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    message = _password_error(response)
    for requirement in missing:
        assert requirement in message


@pytest.mark.parametrize("password", [STRONG, "Aa1!aaaa", "Correct Horse 9 battery", "Pässwörd1#"])
async def test_be_auth_01_register_accepts_strong_password(client, password):
    # Arrange
    payload = _register(password)

    # Act
    response = await client.post("/api/v1/auth/register", json=payload)

    # Assert
    assert response.status_code == 201, response.text


def test_be_auth_01_space_and_symbols_count_as_special():
    # Arrange
    from app.schemas.auth import password_problems

    # Act / Assert
    assert password_problems("Abcdefg1 ") == []
    assert password_problems("Abcdefg1_") == []
    assert password_problems("Abcdefg1€") == []


@pytest.mark.parametrize("password, missing", WEAK)
async def test_be_auth_01_accept_invite_rejects_weak_password(client, db, admin_headers,
                                                              password, missing):
    # Arrange
    _, token = await invited_token(client, db, admin_headers, full_name="Ngozi")

    # Act
    response = await client.post("/api/v1/auth/accept-invite",
                                 json={"token": token, "password": password})

    # Assert
    assert response.status_code == 422
    message = _password_error(response)
    for requirement in missing:
        assert requirement in message


async def test_be_auth_01_accept_invite_accepts_strong_password(client, db, admin_headers):
    # Arrange
    _, token = await invited_token(client, db, admin_headers, full_name="Ngozi")

    # Act
    response = await client.post("/api/v1/auth/accept-invite",
                                 json={"token": token, "password": STRONG})

    # Assert
    assert response.status_code == 200, response.text


async def test_be_auth_01_weak_invite_password_does_not_use_up_the_link(client, db,
                                                                        admin_headers):
    # Arrange
    _, token = await invited_token(client, db, admin_headers, full_name="Ngozi")
    await client.post("/api/v1/auth/accept-invite", json={"token": token, "password": "weak"})

    # Act
    response = await client.post("/api/v1/auth/accept-invite",
                                 json={"token": token, "password": STRONG})

    # Assert
    assert response.status_code == 200


async def test_be_auth_01_login_does_not_apply_the_policy(client, admin):
    # Arrange: an existing account whose password predates the policy
    from tests.support.factories import DEFAULT_PASSWORD
    assert DEFAULT_PASSWORD == DEFAULT_PASSWORD.lower()  # no uppercase, would fail the policy

    # Act
    response = await client.post("/api/v1/auth/login",
                                 json={"email": admin.email, "password": DEFAULT_PASSWORD})

    # Assert
    assert response.status_code == 200
