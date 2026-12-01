import uuid
from datetime import date
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.ai import RecommendationOut
from app.schemas.catalogue import DepartmentOut, ItemOut, SupplierOut
from app.schemas.common import ORMModel, UTCDateTime
from app.schemas.events import EventOut


class PushIn(BaseModel):
    """BE-SYNC-01. Events stay raw here: each one is validated on its own."""
    device_id: str = Field(min_length=1, max_length=100)
    events: list[Any] = Field(max_length=200)


class BatchSyncOut(ORMModel):
    id: uuid.UUID
    item_id: uuid.UUID
    batch_number: str
    expiry_date: date | None
    unit_cost_kobo: int
    supplier_id: uuid.UUID | None
    received_at: UTCDateTime
    version: int


class StockSnapshotRow(BaseModel):
    item_id: uuid.UUID
    on_hand: int
    value_kobo: int
    earliest_expiry: date | None


class BatchSnapshotRow(BaseModel):
    batch_id: uuid.UUID
    item_id: uuid.UUID
    on_hand: int


class PullOut(BaseModel):
    """BE-SYNC-02. Snapshots and recommendations are only on the last page (else null)."""
    items: list[ItemOut]
    departments: list[DepartmentOut]
    suppliers: list[SupplierOut]
    batches: list[BatchSyncOut]
    stock_events: list[EventOut]
    stock_snapshot: list[StockSnapshotRow] | None
    batch_snapshot: list[BatchSnapshotRow] | None
    recommendations: list[RecommendationOut] | None
    cursor: str
    next_cursor: str | None
