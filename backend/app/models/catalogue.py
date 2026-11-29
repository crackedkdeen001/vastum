from sqlalchemy import Boolean, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.base import FacilityMixin, IdMixin, SyncMixin, TimestampMixin

ITEM_CATEGORIES = ("drug", "consumable", "reagent", "equipment", "other")


class Department(IdMixin, TimestampMixin, FacilityMixin, SyncMixin, Base):
    """BE-DM-02."""
    __tablename__ = "department"

    name: Mapped[str] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Item(IdMixin, TimestampMixin, FacilityMixin, SyncMixin, Base):
    """BE-DM-04."""
    __tablename__ = "item"

    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(16))
    base_unit: Mapped[str] = mapped_column(String(32))
    pack_size: Mapped[int | None] = mapped_column(Integer)
    reorder_level: Mapped[int | None] = mapped_column(Integer)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=7)
    shelf_life_days: Mapped[int | None] = mapped_column(Integer)
    waste_weight_grams: Mapped[float | None] = mapped_column(Float)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Supplier(IdMixin, TimestampMixin, FacilityMixin, SyncMixin, Base):
    """BE-DM-05."""
    __tablename__ = "supplier"

    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(32))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
