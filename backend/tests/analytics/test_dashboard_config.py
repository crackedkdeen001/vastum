"""BE-API-31 GET /config/dashboard: the analyst dashboard's embed URL (all roles)."""
import pytest

from app.core.config import get_settings
from tests.support.factories import headers_for, make_user

EMBED = "https://lookerstudio.google.com/embed/reporting/abc/page/1"


@pytest.mark.parametrize("role", ["admin", "logger", "viewer"])
async def test_be_api_31_returns_embed_url_to_every_role(client, db, facility, monkeypatch,
                                                      role):
    # Arrange
    monkeypatch.setattr(get_settings(), "dashboard_embed_url", EMBED)
    headers = headers_for(await make_user(db, facility, role))

    # Act
    response = await client.get("/api/v1/config/dashboard", headers=headers)

    # Assert
    assert response.status_code == 200
    assert response.json() == {"embed_url": EMBED}


async def test_be_api_31_unset_embed_url_is_null(client, monkeypatch, viewer_headers):
    # Arrange
    monkeypatch.setattr(get_settings(), "dashboard_embed_url", "")

    # Act
    response = await client.get("/api/v1/config/dashboard", headers=viewer_headers)

    # Assert
    assert response.json() == {"embed_url": None}


async def test_be_api_31_requires_authentication(client):
    # Arrange: no token.

    # Act
    response = await client.get("/api/v1/config/dashboard")

    # Assert
    assert response.status_code == 401
