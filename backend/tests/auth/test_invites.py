"""BE-API-05, 05a, 05b, 05c and BE-DM-15: invite by email, preview, accept, status."""
import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

import pytest
from sqlalchemy import func, select

from app.models.invite import Invitation
from app.models.user import User
from tests.support.factories import make_user
from tests.support.invite_helpers import get_invitation, invite, invited_token, token_from_link

ACCEPT = "/api/v1/auth/accept-invite"


# ---- POST /users/invite (BE-API-05): link + mailto back to the admin ---------

async def test_be_api_05_invite_returns_the_sign_up_link_for_the_admin(client, db,
                                                                       admin_headers,
                                                                       facility, admin):
    # Arrange
    payload = {"email": "Nurse@Example.com", "role": "logger", "full_name": "Ngozi Nurse"}

    # Act
    response = await client.post("/api/v1/users/invite", json=payload, headers=admin_headers)

    # Assert
    assert response.status_code == 201
    body = response.json()
    # Only the invite and its link: the frontend writes the message and opens mailto.
    assert set(body) == {"id", "email", "mailto", "role", "full_name", "expires_at", "link"}
    assert (body["email"], body["role"]) == ("nurse@example.com", "logger")
    assert body["link"].startswith("http://localhost:5173/invite/accept?token=")
    token = token_from_link(body["link"])
    inv = await db.get(Invitation, uuid.UUID(body["id"]))
    assert inv.token_hash == hashlib.sha256(token.encode()).hexdigest()  # only the hash stored
    assert (inv.facility_id, inv.invited_by, inv.full_name) == (facility.id, admin.id,
                                                                "Ngozi Nurse")
    assert datetime.fromisoformat(body["expires_at"]) == inv.expires_at


async def test_be_api_05_mailto_is_the_recipient_only(client, admin_headers):
    # Arrange / Act: the frontend writes the subject and body and appends them
    body = (await invite(client, admin_headers, email="Ngozi.O+ward3@Example.com")).json()

    # Assert
    assert body["email"] == "ngozi.o+ward3@example.com"
    assert body["mailto"] == "mailto:ngozi.o%2Bward3@example.com"
    assert urlparse(body["mailto"]).query == ""


@pytest.mark.parametrize("role", ["logger", "viewer"])
async def test_be_api_05_loggers_and_viewers_can_be_invited(client, admin_headers, role):
    # Arrange / Act
    response = await invite(client, admin_headers, role=role)

    # Assert
    assert response.status_code == 201
    assert response.json()["role"] == role


async def test_be_api_05_admins_cannot_be_invited(client, admin_headers):
    # Arrange / Act
    response = await invite(client, admin_headers, role="admin")

    # Assert
    assert response.status_code == 422


async def test_be_api_05_logger_and_viewer_cannot_invite(client, logger_headers, viewer_headers):
    # Arrange / Act
    by_logger = await invite(client, logger_headers)
    by_viewer = await invite(client, viewer_headers)

    # Assert
    assert (by_logger.status_code, by_viewer.status_code) == (403, 403)


async def test_be_api_05_inviting_an_existing_user_is_rejected(client, admin, admin_headers):
    # Arrange / Act
    response = await invite(client, admin_headers, email=admin.email.upper())

    # Assert
    assert response.status_code == 409
    assert response.json()["error"]["details"]["field"] == "email"


async def test_be_api_05_pending_invite_at_another_facility_is_rejected(client, admin_headers,
                                                                        other_admin_headers):
    # Arrange
    await invite(client, other_admin_headers, email="shared@example.com")

    # Act
    response = await invite(client, admin_headers, email="shared@example.com")

    # Assert
    assert response.status_code == 409


async def test_be_api_05_reinvite_revokes_the_old_link(client, db, admin_headers):
    # Arrange
    old_id, old_token = await invited_token(client, db, admin_headers)

    # Act
    new_id, new_token = await invited_token(client, db, admin_headers)

    # Assert
    assert new_id != old_id and new_token != old_token
    assert (await get_invitation(db, old_id)).revoked_at is not None
    old_preview = await client.get(f"/api/v1/auth/invites/{old_token}")
    assert old_preview.json()["error"]["code"] == "INVITE_INVALID"
    assert (await client.get(f"/api/v1/auth/invites/{new_token}")).status_code == 200


async def test_be_api_05_invite_expires_after_7_days(client, db, admin_headers):
    # Arrange / Act
    inv_id, _ = await invited_token(client, db, admin_headers)

    # Assert
    lifetime = (await db.get(Invitation, inv_id)).expires_at - datetime.now(UTC)
    assert timedelta(days=6, hours=23) < lifetime <= timedelta(days=7)


# ---- GET /auth/invites/{token} (BE-API-05a) --------------------------------

async def test_be_api_05a_preview_shows_who_and_where(client, db, admin_headers, facility):
    # Arrange
    _, token = await invited_token(client, db, admin_headers, full_name="Ngozi Nurse")

    # Act
    response = await client.get(f"/api/v1/auth/invites/{token}")

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert (body["email"], body["role"], body["full_name"], body["facility_name"]) == (
        "nurse@example.com", "logger", "Ngozi Nurse", facility.name)
    assert body["expires_at"]


async def test_be_api_05a_unknown_token_is_invite_invalid(client):
    # Arrange / Act
    response = await client.get("/api/v1/auth/invites/not-a-real-token")

    # Assert
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVITE_INVALID"


async def test_be_api_05a_expired_token_is_invite_expired(client, db, admin_headers):
    # Arrange
    inv_id, token = await invited_token(client, db, admin_headers)
    inv = await db.get(Invitation, inv_id)
    inv.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db.flush()

    # Act
    response = await client.get(f"/api/v1/auth/invites/{token}")

    # Assert
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVITE_EXPIRED"


# ---- POST /auth/accept-invite (BE-API-05b) ---------------------------------

async def test_be_api_05b_accept_creates_user_and_logs_them_in(client, db, admin_headers,
                                                               facility):
    # Arrange
    inv_id, token = await invited_token(client, db, admin_headers, full_name="Ngozi Nurse")

    # Act
    response = await client.post(ACCEPT, json={"token": token, "password": "Nurse-passw0rd"})

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert (body["user"]["email"], body["user"]["role"], body["user"]["full_name"]) == (
        "nurse@example.com", "logger", "Ngozi Nurse")
    assert body["user"]["facility_id"] == str(facility.id)
    me = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    login = await client.post("/api/v1/auth/login",
                              json={"email": "nurse@example.com", "password": "Nurse-passw0rd"})
    assert login.status_code == 200
    inv = await get_invitation(db, inv_id)
    assert inv.accepted_at is not None and str(inv.accepted_user_id) == body["user"]["id"]


async def test_be_api_05b_full_name_given_on_accept_wins(client, db, admin_headers):
    # Arrange
    _, token = await invited_token(client, db, admin_headers, full_name="Typo Nmae")

    # Act
    body = (await client.post(ACCEPT, json={"token": token, "password": "Nurse-passw0rd",
                                            "full_name": "Ngozi Nurse"})).json()

    # Assert
    assert body["user"]["full_name"] == "Ngozi Nurse"


async def test_be_api_05b_full_name_required_when_invite_has_none(client, db, admin_headers):
    # Arrange
    _, token = await invited_token(client, db, admin_headers)

    # Act
    response = await client.post(ACCEPT, json={"token": token, "password": "Nurse-passw0rd"})

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["details"]["field"] == "full_name"


async def test_be_api_05b_link_is_single_use(client, db, admin_headers):
    # Arrange
    _, token = await invited_token(client, db, admin_headers, full_name="N")
    await client.post(ACCEPT, json={"token": token, "password": "Nurse-passw0rd"})

    # Act
    again = await client.post(ACCEPT, json={"token": token, "password": "Other-passw0rd"})

    # Assert
    assert again.status_code == 400
    assert again.json()["error"]["code"] == "INVITE_INVALID"
    count = await db.scalar(select(func.count()).select_from(User)
                            .where(User.email == "nurse@example.com"))
    assert count == 1


async def test_be_api_05b_expired_link_cannot_be_accepted(client, db, admin_headers):
    # Arrange
    inv_id, token = await invited_token(client, db, admin_headers, full_name="N")
    (await db.get(Invitation, inv_id)).expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db.flush()

    # Act
    response = await client.post(ACCEPT, json={"token": token, "password": "Nurse-passw0rd"})

    # Assert
    assert response.json()["error"]["code"] == "INVITE_EXPIRED"


async def test_be_api_05b_short_password_is_rejected(client, db, admin_headers):
    # Arrange
    _, token = await invited_token(client, db, admin_headers, full_name="N")

    # Act
    response = await client.post(ACCEPT, json={"token": token, "password": "short"})

    # Assert
    assert response.status_code == 422


async def test_be_api_05b_accept_marks_the_invitation_used(client, db, admin_headers):
    # Arrange
    inv_id, token = await invited_token(client, db, admin_headers, full_name="N")

    # Act
    await client.post(ACCEPT, json={"token": token, "password": "Nurse-passw0rd"})

    # Assert
    assert (await get_invitation(db, inv_id)).accepted_at is not None


async def test_be_api_05b_email_registered_meanwhile_is_rejected(client, db, admin_headers,
                                                                 other_facility):
    # Arrange
    _, token = await invited_token(client, db, admin_headers, full_name="N")
    await make_user(db, other_facility, "admin", email="nurse@example.com")

    # Act
    response = await client.post(ACCEPT, json={"token": token, "password": "Nurse-passw0rd"})

    # Assert
    assert response.status_code == 409


# ---- GET /users/invites/{id} (BE-API-05c) ----------------------------------

async def test_be_api_05c_admin_sees_invite_status(client, db, admin_headers):
    # Arrange
    inv_id, token = await invited_token(client, db, admin_headers)

    # Act
    response = await client.get(f"/api/v1/users/invites/{inv_id}", headers=admin_headers)

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["email"], body["role"]) == ("PENDING", "nurse@example.com",
                                                             "logger")
    assert "delivery" not in body
    assert token not in response.text  # the link is only ever shown at invite time


async def test_be_api_05c_status_reflects_accept_expiry_and_revocation(client, db,
                                                                       admin_headers):
    # Arrange
    accepted_id, token = await invited_token(client, db, admin_headers, email="a@example.com",
                                             full_name="A")
    await client.post(ACCEPT, json={"token": token, "password": "A-passw0rd"})
    expired_id, _ = await invited_token(client, db, admin_headers, email="e@example.com")
    (await db.get(Invitation, expired_id)).expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db.flush()
    revoked_id, _ = await invited_token(client, db, admin_headers, email="r@example.com")
    await invite(client, admin_headers, email="r@example.com")  # revokes the first

    # Act
    statuses = {}
    for name, inv_id in (("accepted", accepted_id), ("expired", expired_id),
                         ("revoked", revoked_id)):
        body = (await client.get(f"/api/v1/users/invites/{inv_id}", headers=admin_headers)).json()
        statuses[name] = body["status"]

    # Assert
    assert statuses == {"accepted": "ACCEPTED", "expired": "EXPIRED", "revoked": "REVOKED"}


async def test_be_api_05c_other_facility_and_non_admins_cannot_see_invite(
        client, db, admin_headers, other_admin_headers, logger_headers):
    # Arrange
    inv_id, _ = await invited_token(client, db, admin_headers)

    # Act
    foreign = await client.get(f"/api/v1/users/invites/{inv_id}", headers=other_admin_headers)
    logger = await client.get(f"/api/v1/users/invites/{inv_id}", headers=logger_headers)

    # Assert
    assert (foreign.status_code, logger.status_code) == (404, 403)


async def test_be_api_05c_invite_link_token_is_never_in_logs(client, db, admin_headers, caplog):
    # Arrange
    caplog.set_level("DEBUG")

    # Act
    inv_id, token = await invited_token(client, db, admin_headers)
    await client.get(f"/api/v1/users/invites/{inv_id}", headers=admin_headers)

    # Assert
    assert token not in caplog.text


async def test_be_api_05_invited_person_cannot_log_in_before_accepting(client, db,
                                                                       admin_headers):
    # Arrange
    await invited_token(client, db, admin_headers)

    # Act
    response = await client.post("/api/v1/auth/login",
                                 json={"email": "nurse@example.com", "password": "anything-1"})

    # Assert
    assert response.status_code == 401


async def test_be_api_05_accepted_user_counts_for_permissions(client, db, admin_headers):
    # Arrange
    _, token = await invited_token(client, db, admin_headers, role="viewer", full_name="V")
    body = (await client.post(ACCEPT, json={"token": token, "password": "Viewer-pass1"})).json()
    headers = {"Authorization": f"Bearer {body['access_token']}"}

    # Act
    response = await client.post("/api/v1/departments", json={"name": "X"}, headers=headers)

    # Assert
    assert response.status_code == 403
