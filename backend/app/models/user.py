from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import FacilityMixin, IdMixin, TimestampMixin

ROLES = ("admin", "logger", "viewer")


class User(IdMixin, TimestampMixin, FacilityMixin, Base):
    """BE-DM-03. Table is app_user because "user" is reserved in Postgres."""
    __tablename__ = "app_user"

    full_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320))  # stored lower-case, unique
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
