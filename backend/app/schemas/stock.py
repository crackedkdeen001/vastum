import uuid
from datetime import date

from pydantic import BaseModel

from app.schemas.common import UTCDateTime


class StockRow(BaseModel):
    """BE-API-14: one row per item."""
    item_id: uuid.UUID
    name: str
    category: str
    base_unit: str
    is_active: bool
    on_hand: int
    reorder_level: int | None
    below_reorder: bool
    earliest_expiry: date | None
    value_kobo: int


class BatchRow(BaseModel):
    """BE-API-15: one row per batch with stock."""
    batch_id: uuid.UUID
    batch_number: str
    expiry_date: date | None
    days_to_expiry: int | None
    on_hand: int
    unit_cost_kobo: int
    value_kobo: int
    received_at: UTCDateTime
