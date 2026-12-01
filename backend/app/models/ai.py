import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import ClassVar

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import FacilityMixin, IdMixin, TimestampMixin

RECOMMENDATION_TYPES = ("REORDER", "EXPIRY_RISK", "WASTE_ANOMALY", "OVERSTOCK")
RECOMMENDATION_STATUSES = ("OPEN", "DONE", "DISMISSED")


class Forecast(IdMixin, FacilityMixin, Base):
    """BE-DM-09. Only the latest run per item is kept."""
    __tablename__ = "forecast"

    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("item.id"))
    week_start: Mapped[date] = mapped_column(Date)
    forecast_qty: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    method: Mapped[str] = mapped_column(String(16))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Recommendation(IdMixin, TimestampMixin, FacilityMixin, Base):
    """BE-DM-10. resolved_at/resolved_by record who marked it DONE or DISMISSED, when."""
    __tablename__ = "recommendation"
    __mapper_args__: ClassVar[dict] = {"eager_defaults": True}

    type: Mapped[str] = mapped_column(String(16))
    item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("item.id"))
    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True),
                                                            ForeignKey("department.id"))
    title: Mapped[str] = mapped_column(String(80))
    explanation: Mapped[str] = mapped_column(String(300))
    evidence: Mapped[dict] = mapped_column(JSONB)
    estimated_saving_kobo: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(10), default="OPEN")
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True),
                                                          ForeignKey("app_user.id"))


class AiJob(IdMixin, FacilityMixin, Base):
    """Gap G4: one AI run (nightly or "Re-analyse"), polled by GET /ai/jobs/{id}."""
    __tablename__ = "ai_job"

    trigger: Mapped[str] = mapped_column(String(10))   # SCHEDULED | MANUAL
    status: Mapped[str] = mapped_column(String(10))    # RUNNING | SUCCEEDED | FAILED
    started_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True),
                                                         ForeignKey("app_user.id"))
    as_of: Mapped[date | None] = mapped_column(Date)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    items_forecast: Mapped[int] = mapped_column(Integer, default=0)
    recommendations_created: Mapped[int] = mapped_column(Integer, default=0)
    recommendations_updated: Mapped[int] = mapped_column(Integer, default=0)
    explained_by_model: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
