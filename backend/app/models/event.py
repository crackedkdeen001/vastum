import uuid
from datetime import datetime
from typing import ClassVar

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    FetchedValue,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import FacilityMixin, TimestampMixin

EVENT_TYPES = ("STOCK_IN", "USAGE", "WASTE", "COUNT_ADJUST", "TRANSFER", "REVERSAL")
WASTE_REASONS = ("EXPIRED", "DAMAGED", "SPOILED", "LOST", "OVERSTOCK_DISPOSAL")
SOURCES = ("MANUAL", "IMPORT", "DB_SYNC")


def _fk(target: str):
    return mapped_column(UUID(as_uuid=True), ForeignKey(f"{target}.id"))


class StockEvent(TimestampMixin, FacilityMixin, Base):
    """BE-DM-07. Append-only: the database rejects UPDATE and DELETE (BE-0)."""
    __tablename__ = "stock_event"
    # Fetch server defaults (recorded_at, sync_seq, ...) via RETURNING on insert.
    __mapper_args__: ClassVar[dict] = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    type: Mapped[str] = mapped_column(String(16))
    item_id: Mapped[uuid.UUID] = _fk("item")
    batch_id: Mapped[uuid.UUID | None] = _fk("batch")
    quantity: Mapped[int] = mapped_column(Integer)
    department_id: Mapped[uuid.UUID | None] = _fk("department")
    to_department_id: Mapped[uuid.UUID | None] = _fk("department")
    waste_reason: Mapped[str | None] = mapped_column(String(24))
    reverses_event_id: Mapped[uuid.UUID | None] = _fk("stock_event")
    delta_sign: Mapped[int | None] = mapped_column(SmallInteger)
    group_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    note: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                  server_default=func.now())
    user_id: Mapped[uuid.UUID] = _fk("app_user")
    source: Mapped[str] = mapped_column(String(16), default="MANUAL")
    client_device_id: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(16))
    reject_reason: Mapped[str | None] = mapped_column(String(40))
    warnings: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list)
    clock_skew: Mapped[bool] = mapped_column(Boolean, default=False)  # BE-SYNC-06
    sync_seq: Mapped[int | None] = mapped_column(BigInteger, server_default=FetchedValue())
