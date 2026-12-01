"""BE-API-43: the admin's list of invitations, with status, never the link."""
from datetime import UTC, datetime, timedelta

from tests.support.invite_helpers import get_invitation, invite, invited_token


async def list_invites(client, headers, **params):
    response = await client.get("/api/v1/users/invites", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def test_be_api_43_lists_invites_newest_first_with_status(client, db, admin_headers):
    # Arrange
    accepted_id, token = await invited_token(client, db, admin_headers, email="a@example.com")
    accepted = await client.post("/api/v1/auth/accept-invite",
                                 json={"token": token, "password": "Nurse-passw0rd",
                                       "full_name": "Ada"})
    assert accepted.status_code == 200, accepted.text
    expired_id, _ = await invited_token(client, db, admin_headers, email="b@example.com")
    (await get_invitation(db, expired_id)).expires_at = datetime.now(UTC) - timedelta(hours=1)
    await db.flush()
    revoked_id, _ = await invited_token(client, db, admin_headers, email="c@example.com")
    await invite(client, admin_headers, email="c@example.com")  # re-invite revokes the first
    pending = (await invite(client, admin_headers, email="d@example.com")).json()

    # Act
    body = await list_invites(client, admin_headers)

    # Assert
    status = {row["id"]: row["status"] for row in body["data"]}
    assert status[str(accepted_id)] == "ACCEPTED"
    assert status[str(expired_id)] == "EXPIRED"
    assert status[str(revoked_id)] == "REVOKED"
    assert status[pending["id"]] == "PENDING"
    created = [row["created_at"] for row in body["data"]]
    assert created == sorted(created, reverse=True)
    assert all("link" not in row and "token" not in row and "token_hash" not in row
               for row in body["data"])


async def test_be_api_43_filters_by_status(client, db, admin_headers):
    # Arrange
    expired_id, _ = await invited_token(client, db, admin_headers, email="old@example.com")
    (await get_invitation(db, expired_id)).expires_at = datetime.now(UTC) - timedelta(hours=1)
    await db.flush()
    pending = (await invite(client, admin_headers, email="new@example.com")).json()

    # Act
    pending_only = await list_invites(client, admin_headers, status="PENDING")
    expired_only = await list_invites(client, admin_headers, status="EXPIRED")

    # Assert
    assert [row["id"] for row in pending_only["data"]] == [pending["id"]]
    assert [row["id"] for row in expired_only["data"]] == [str(expired_id)]


async def test_be_api_43_pages_and_tenancy(client, admin_headers, other_admin_headers):
    # Arrange
    for n in range(3):
        await invite(client, admin_headers, email=f"n{n}@example.com")
    await invite(client, other_admin_headers, email="elsewhere@example.com")

    # Act
    page1 = await list_invites(client, admin_headers, limit=2)
    page2 = await list_invites(client, admin_headers, limit=2, cursor=page1["next_cursor"])

    # Assert
    emails = [row["email"] for row in page1["data"] + page2["data"]]
    assert sorted(emails) == ["n0@example.com", "n1@example.com", "n2@example.com"]
    assert page2["next_cursor"] is None


async def test_be_api_43_only_admins_list_invites(client, logger_headers, admin_headers):
    # Act
    by_logger = await client.get("/api/v1/users/invites", headers=logger_headers)
    bad_status = await client.get("/api/v1/users/invites", params={"status": "LOST"},
                                  headers=admin_headers)

    # Assert
    assert by_logger.status_code == 403
    assert bad_status.status_code == 422
