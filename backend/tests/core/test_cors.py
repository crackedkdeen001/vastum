"""The frontend (a Vercel deployment) calls the API cross-origin."""
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app

ALLOWED = "https://vastum.vercel.app"


def _client() -> AsyncClient:
    settings = Settings(cors_origins=ALLOWED, _env_file=None)
    return AsyncClient(transport=ASGITransport(app=create_app(settings)), base_url="http://test")


async def test_cors_preflight_from_allowed_origin_is_accepted():
    # Arrange
    headers = {
        "Origin": ALLOWED,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    }

    # Act
    async with _client() as client:
        response = await client.options("/api/v1/health", headers=headers)

    # Assert
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED


async def test_cors_preflight_from_unknown_origin_gets_no_allow_header():
    # Arrange
    headers = {"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}

    # Act
    async with _client() as client:
        response = await client.options("/api/v1/health", headers=headers)

    # Assert
    assert "access-control-allow-origin" not in response.headers
