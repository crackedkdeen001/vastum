"""Helpers for invite tests: the admin gets the sign-up link back and sends it themselves."""
import uuid
from urllib.parse import parse_qs, urlparse

from app.models.invite import Invitation


async def invite(client, headers, email="nurse@example.com", role="logger", **extra):
    return await client.post("/api/v1/users/invite",
                             json={"email": email, "role": role, **extra}, headers=headers)


def token_from_link(link: str) -> str:
    return parse_qs(urlparse(link).query)["token"][0]


async def invited_token(client, db, headers, **kwargs) -> tuple[uuid.UUID, str]:
    response = await invite(client, headers, **kwargs)
    assert response.status_code == 201, response.text
    body = response.json()
    return uuid.UUID(body["id"]), token_from_link(body["link"])


async def get_invitation(db, inv_id) -> Invitation:
    return await db.get(Invitation, inv_id, populate_existing=True)
