from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    cors_origins: str = "http://localhost:5173"
    enable_scheduler: bool = True
    jwt_secret: str = "dev-only-change-me"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    dashboard_embed_url: str = ""
    analyst_db_password: str = ""
    connection_encryption_key: str = ""
    # Outgoing email (BE-MAIL). Without an API key invites queue until it is set.
    resend_api_key: str = ""
    resend_base_url: str = "https://api.resend.com"
    email_from: str = "Vastum <onboarding@resend.dev>"
    frontend_url: str = "http://localhost:5173"
    invite_ttl_hours: int = 168
    # Fernet key for secrets at rest (invite link tokens in the outbox). If unset, one
    # is derived from JWT_SECRET so development works without extra setup.
    app_encryption_key: str = ""

    @field_validator("database_url", "test_database_url")
    @classmethod
    def _normalise(cls, v: str) -> str:
        return normalise_db_url(v)

    @model_validator(mode="after")
    def _production_secrets(self) -> "Settings":
        if self.environment == "production" and len(self.jwt_secret) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters in production")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
