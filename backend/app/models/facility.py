from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import IdMixin, TimestampMixin


class Facility(IdMixin, TimestampMixin, Base):
    """BE-DM-01."""
    __tablename__ = "facility"

    name: Mapped[str] = mapped_column(String(200))
    state: Mapped[str | None] = mapped_column(String(100))
    lga: Mapped[str | None] = mapped_column(String(100))
    timezone: Mapped[str] = mapped_column(String(64), default="Africa/Lagos")
    currency: Mapped[str] = mapped_column(String(3), default="NGN")
    system_code: Mapped[str | None] = mapped_column(String(32))
