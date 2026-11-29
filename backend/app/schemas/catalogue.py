import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.common import ORMModel, StrictModel

Category = Literal["drug", "consumable", "reagent", "equipment", "other"]
Name = Field(min_length=1, max_length=200)
OptionalName = Field(None, min_length=1, max_length=200)  # PATCH: optional


class _CatalogueOut(ORMModel):
    id: uuid.UUID
    facility_id: uuid.UUID
    name: str
    is_active: bool
    version: int
    created_at: datetime
    updated_at: datetime


class _PatchBase(StrictModel):
    # BE-SYNC-04: the version the client last saw; omitted = last write wins.
    version: int | None = None
    is_active: bool | None = None


# ---- departments -----------------------------------------------------------

class DepartmentIn(StrictModel):
    name: str = Name
    is_active: bool = True


class DepartmentPatch(_PatchBase):
    name: str | None = OptionalName


class DepartmentOut(_CatalogueOut):
    pass


# ---- suppliers -------------------------------------------------------------

class SupplierIn(StrictModel):
    name: str = Name
    phone: str | None = Field(None, max_length=32)
    is_active: bool = True


class SupplierPatch(_PatchBase):
    name: str | None = OptionalName
    phone: str | None = Field(None, max_length=32)


class SupplierOut(_CatalogueOut):
    phone: str | None


# ---- items -----------------------------------------------------------------

class _ItemFields(StrictModel):
    pack_size: int | None = Field(None, gt=0)
    reorder_level: int | None = Field(None, ge=0)
    shelf_life_days: int | None = Field(None, gt=0)
    waste_weight_grams: float | None = Field(None, ge=0)


class ItemIn(_ItemFields):
    name: str = Name
    category: Category
    base_unit: str = Field(min_length=1, max_length=32)
    lead_time_days: int = Field(7, ge=0)
    is_active: bool = True


class ItemPatch(_PatchBase, _ItemFields):
    name: str | None = OptionalName
    category: Category | None = None
    base_unit: str | None = Field(None, min_length=1, max_length=32)
    lead_time_days: int | None = Field(None, ge=0)


class ItemOut(_CatalogueOut):
    category: Category
    base_unit: str
    pack_size: int | None
    reorder_level: int | None
    lead_time_days: int
    shelf_life_days: int | None
    waste_weight_grams: float | None
