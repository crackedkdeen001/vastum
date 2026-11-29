"""BE-API-05, 05a, 05b, 05c and BE-DM-15: invite by email, preview, accept, status."""
import hashlib
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.models.invite import EmailOutbox, Invitation
from app.models.user import User
from tests.support.factories import make_user
from tests.support.invite_helpers import get_invitation, invitation_id, invite, invited_token

ACCEPT = "/api/v1/auth/accept-invite"


# ---- POST /users/invite (BE-API-05) ----------------------------------------

async def test_be_api_05_invite_returns_empty_200_with_location(client, app, db, admin_headers,
                                                                facility, admin):
    # Arrange
    payload = {"email": "Nurse@Example.com", "role": "logger", "full_name": "Ngozi Nurse"}

    # Act
    response = await client.post("/api/v1/users/invite", json=payload, headers=admin_headers)

    # Assert
    assert response.status_code == 200
    assert response.content == b""
    inv_id = invitation_id(response)
    assert response.headers["location"] == f"/api/v1/users/invites/{inv_id}"
    inv = await db.get(Invitation, inv_id)
    assert (inv.email, inv.role, inv.full_name) == ("nurse@example.com", "logger", "Ngozi Nurse")
    assert (inv.facility_id, inv.invited_by) == (facility.id, admin.id)
    outbox = await db.scalar(select(EmailOutbox).where(EmailOutbox.invitation_id == inv_id))
    assert (outbox.status, outbox.to_email, outbox.attempts) == ("PENDING", "nurse@example.com", 0)
    assert app.state.triggered == [outbox.id]  # BE-MAIL-01: background attempt kicked off


async def test_be_dm_15_only_a_hash_of_the_token_is_stored(client, db, admin_headers):
    # Arrange / Act
    inv_id, token = await invited_token(client, db, admin_headers)

    # Assert
    inv = await db.get(Invitation, inv_id)
    assert inv.token_hash == hashlib.sha256(token.encode()).hexdigest()
    outbox = await db.scalar(select(EmailOutbox).where(EmailOutbox.invitation_id == inv_id))
    assert token not in outbox.payload_encrypted  # encrypted at rest
    assert len(token) >= 40


async def test_be_api_05_invite_expires_after_7_days(client, db, admin_headers):
    # Arrange / Act
    inv_id, _ = await invited_token(client, db, admin_headers)

    # Assert
    inv = await db.get(Invitation, inv_id)
    lifetime = inv.expires_at - datetime.now(UTC)
    assert timedelta(days=6, hours=23) < lifetime <= timedelta(days=7)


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


async def test_be_api_05_reinvite_revokes_old_link_and_cancels_its_email(client, db,
                                                                         admin_headers):
    # Arrange
    old_id, old_token = await invited_token(client, db, admin_headers)

    # Act
    new_id, new_token = await invited_token(client, db, admin_headers)

    # Assert
    assert new_id != old_id
    assert (await get_invitation(db, old_id)).revoked_at is not None
    old_mail = await db.scalar(select(EmailOutbox).where(EmailOutbox.invitation_id == old_id))
    assert old_mail.status == "CANCELLED"
    assert old_mail.payload_encrypted is None
    old_preview = await client.get(f"/api/v1/auth/invites/{old_token}")
    assert old_preview.json()["error"]["code"] == "INVITE_INVALID"
    assert (await client.get(f"/api/v1/auth/invites/{new_token}")).status_code == 200


async def test_be_api_05_invite_with_unknown_role_is_422(client, admin_headers):
    # Arrange / Act
    response = await invite(client, admin_headers, role="superuser")

    # Assert
    assert response.status_code == 422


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


async def test_be_api_05b_accept_cancels_unsent_email(client, db, admin_headers):
    # Arrange
    inv_id, token = await invited_token(client, db, admin_headers, full_name="N")

    # Act
    await client.post(ACCEPT, json={"token": token, "password": "Nurse-passw0rd"})

    # Assert
    mail = await db.scalar(select(EmailOutbox).where(EmailOutbox.invitation_id == inv_id))
    await db.refresh(mail)
    assert (mail.status, mail.payload_encrypted) == ("CANCELLED", None)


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

async def test_be_api_05c_admin_sees_invite_and_delivery_status(client, db, admin_headers):
    # Arrange
    inv_id, token = await invited_token(client, db, admin_headers)

    # Act
    response = await client.get(f"/api/v1/users/invites/{inv_id}", headers=admin_headers)

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["email"], body["role"]) == ("PENDING", "nurse@example.com",
                                                             "logger")
    assert body["delivery"]["status"] == "PENDING"
    assert body["delivery"]["attempts"] == 0
    assert token not in response.text  # BE-MAIL-08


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
