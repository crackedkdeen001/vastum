import json
from datetime import date
from functools import lru_cache
from typing import Annotated, Any, Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def normalise_db_url(url: str) -> str:
    """Render (and most hosts) give postgres:// or postgresql:// URLs; SQLAlchemy needs a driver."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg://vastum:vastum@localhost:5432/vastum"
    test_database_url: str = "postgresql+psycopg://vastum:vastum@localhost:5432/vastum_test"
    db_pool_size: int = 5
    db_max_overflow: int = 5
    # Allowed browser origins (the Vercel frontend). From the environment it can be a
    # comma-separated string or a JSON array; NoDecode stops pydantic-settings from
    # insisting on JSON so CORS_ORIGINS=https://a.vercel.app works too.
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://localhost:5174",
    ]
    enable_scheduler: bool = True
    jwt_secret: str = "dev-only-change-me"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    # BE-AI-06 free-tier protection: calls per AI run, spacing between calls, timeout each.
    gemini_max_calls_per_run: int = 20
    gemini_min_interval_seconds: float = 4.0
    gemini_timeout_seconds: float = 10.0
    # BE-AI-01: "ses" (simple exponential smoothing) or "holt" (adds a trend) until the
    # analyst's DA-MOD settings arrive.
    ai_forecast_method: Literal["ses", "holt"] = "ses"
    # Run the AI as of this Lagos date instead of today (the demo ledger ends 2024-12-31).
    ai_as_of_date: date | None = None
    dashboard_embed_url: str = ""
    analyst_db_password: str = ""
    connection_encryption_key: str = ""
    db_link_timeout_seconds: float = 10.0
    # Invite links point here: {FRONTEND_URL}/invite/accept?token=... (BE-API-05)
    frontend_url: str = "http://localhost:5173"
    invite_ttl_hours: int = 168
    # Fernet key for secrets at rest (invite link tokens in the outbox). If unset, one
    # is derived from JWT_SECRET so development works without extra setup.
    app_encryption_key: str = ""

    @field_validator("ai_as_of_date", mode="before")
    @classmethod
    def _blank_date(cls, v: Any) -> Any:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_origins(cls, v: Any) -> Any:
        if isinstance(v, str):
            text = v.strip()
            v = json.loads(text) if text.startswith("[") else text.split(",")
        if isinstance(v, list | tuple):
            return [str(o).strip() for o in v if str(o).strip()]
        return v

    @field_validator("database_url", "test_database_url")
    @classmethod
    def _normalise(cls, v: str) -> str:
        return normalise_db_url(v)

    @model_validator(mode="after")
    def _production_secrets(self) -> "Settings":
        if self.environment == "production" and len(self.jwt_secret) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters in production")
        return self



@lru_cache
def get_settings() -> Settings:
    return Settings()
