"""Deployment config (Render): DB URL normalisation and CORS origins."""
import pytest

from app.core.config import Settings


@pytest.mark.parametrize(
    "raw",
    [
        "postgres://u:p@dpg-abc.oregon-postgres.render.com/vastum",
        "postgresql://u:p@dpg-abc.oregon-postgres.render.com/vastum",
    ],
)
async def test_render_style_database_url_is_normalised_to_psycopg(raw):
    # Arrange
    expected = "postgresql+psycopg://u:p@dpg-abc.oregon-postgres.render.com/vastum"

    # Act
    settings = Settings(database_url=raw, _env_file=None)

    # Assert
    assert settings.database_url == expected


async def test_database_url_query_string_is_preserved():
    # Arrange
    raw = "postgresql://u:p@host/db?sslmode=require"

    # Act
    settings = Settings(database_url=raw, _env_file=None)

    # Assert
    assert settings.database_url == "postgresql+psycopg://u:p@host/db?sslmode=require"


async def test_database_url_with_explicit_driver_is_unchanged():
    # Arrange
    raw = "postgresql+psycopg://u:p@localhost:5432/vastum"

    # Act
    settings = Settings(database_url=raw, _env_file=None)

    # Assert
    assert settings.database_url == raw


async def test_test_database_url_is_normalised_too():
    # Arrange
    raw = "postgres://u:p@localhost/vastum_test"

    # Act
    settings = Settings(test_database_url=raw, _env_file=None)

    # Assert
    assert settings.test_database_url == "postgresql+psycopg://u:p@localhost/vastum_test"


async def test_cors_origins_default_is_a_list_of_local_dev_origins():
    # Arrange / Act
    settings = Settings(_env_file=None)

    # Assert
    assert settings.cors_origins == ["http://localhost:5173", "http://localhost:5174"]


def test_cors_origins_accepts_a_python_list():
    # Arrange
    origins = ["https://vastum.vercel.app", " http://localhost:5173 "]

    # Act
    settings = Settings(cors_origins=origins, _env_file=None)

    # Assert
    assert settings.cors_origins == ["https://vastum.vercel.app", "http://localhost:5173"]


@pytest.mark.parametrize("raw", [
    "https://vastum.vercel.app, http://localhost:5173 ,",          # comma-separated
    '["https://vastum.vercel.app", "http://localhost:5173"]',      # JSON array
])
def test_cors_origins_env_var_accepts_comma_list_or_json(monkeypatch, raw):
    # Arrange
    monkeypatch.setenv("CORS_ORIGINS", raw)

    # Act
    settings = Settings(_env_file=None)

    # Assert
    assert settings.cors_origins == ["https://vastum.vercel.app", "http://localhost:5173"]


def test_cors_origins_single_origin_env_var(monkeypatch):
    # Arrange: the form used in .env and the Render dashboard
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173")

    # Act
    settings = Settings(_env_file=None)

    # Assert
    assert settings.cors_origins == ["http://localhost:5173"]


def test_production_rejects_short_jwt_secret():
    # Arrange
    weak = {"environment": "production", "jwt_secret": "change-me", "_env_file": None}

    # Act / Assert
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(**weak)


async def test_production_accepts_long_jwt_secret():
    # Arrange
    strong = {"environment": "production", "jwt_secret": "x" * 32, "_env_file": None}

    # Act
    settings = Settings(**strong)

    # Assert
    assert settings.jwt_secret == "x" * 32
