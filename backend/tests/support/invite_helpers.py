"""Helpers for invite tests: send an invite and read the link token the email would carry."""
import uuid

from sqlalchemy import select

from app.core.crypto import decrypt
from app.models.invite import EmailOutbox, Invitation


async def invite(client, headers, email="nurse@example.com", role="logger", **extra):
    return await client.post("/api/v1/users/invite",
                             json={"email": email, "role": role, **extra}, headers=headers)


def invitation_id(response) -> uuid.UUID:
    return uuid.UUID(response.headers["location"].rsplit("/", 1)[1])


async def link_token(db, inv_id: uuid.UUID) -> str:
    """The raw token inside the queued email (what the invitee would click)."""
    row = await db.scalar(select(EmailOutbox).where(EmailOutbox.invitation_id == inv_id)
                          .order_by(EmailOutbox.created_at.desc()))
    return decrypt(row.payload_encrypted)


async def invited_token(client, db, headers, **kwargs) -> tuple[uuid.UUID, str]:
    response = await invite(client, headers, **kwargs)
    assert response.status_code == 200, response.text
    inv_id = invitation_id(response)
    return inv_id, await link_token(db, inv_id)


async def get_invitation(db, inv_id) -> Invitation:
    return await db.get(Invitation, inv_id, populate_existing=True)
