import uuid
from typing import ClassVar

from sqlalchemy import Boolean, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import FacilityMixin, IdMixin, TimestampMixin

ALERT_TYPES = ("LOW_STOCK", "NEAR_EXPIRY", "WASTE_SPIKE", "CONNECTION_FAILING", "STOCK_CONFLICT")


class Alert(IdMixin, TimestampMixin, FacilityMixin, Base):
    """BE-DM-11. Raised by BE-RULE-07 (STOCK_CONFLICT) and BE-IMP-12 (CONNECTION_FAILING)."""
    __tablename__ = "alert"
    __mapper_args__: ClassVar[dict] = {"eager_defaults": True}

    type: Mapped[str] = mapped_column(String(24))
    item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("item.id"))
    connection_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("db_connection.id"))
    message: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
