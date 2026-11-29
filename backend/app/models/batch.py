import uuid
from datetime import date, datetime
from typing import ClassVar

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import FacilityMixin, IdMixin, SyncMixin, TimestampMixin


class Batch(IdMixin, TimestampMixin, FacilityMixin, SyncMixin, Base):
    """BE-DM-06. One received lot of an item with its own expiry and unit cost."""
    __tablename__ = "batch"
    __mapper_args__: ClassVar[dict] = {"eager_defaults": True}

    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("item.id"))
    batch_number: Mapped[str] = mapped_column(String(100))
    expiry_date: Mapped[date | None] = mapped_column(Date)
    unit_cost_kobo: Mapped[int] = mapped_column(BigInteger)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True),
                                                          ForeignKey("supplier.id"))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
