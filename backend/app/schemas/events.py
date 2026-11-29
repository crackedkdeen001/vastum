import uuid
from datetime import date
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import ORMModel, UTCDateTime

EventType = Literal["STOCK_IN", "USAGE", "WASTE", "COUNT_ADJUST", "TRANSFER", "REVERSAL"]
WasteReason = Literal["EXPIRED", "DAMAGED", "SPOILED", "LOST", "OVERSTOCK_DISPOSAL"]
Status = Literal["ACCEPTED", "REJECTED"]

_MAX_QTY = 1_000_000_000


class EventIn(BaseModel):
    """BE-API-10. Unknown extra fields are ignored so offline clients can carry local state."""
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: uuid.UUID
    type: EventType
    item_id: uuid.UUID
    # Any integer: quantity <= 0 is stored as REJECTED rather than refused (BE-RULE-05).
    quantity: int = Field(ge=-_MAX_QTY, le=_MAX_QTY)
    occurred_at: AwareDatetime
    batch_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    to_department_id: uuid.UUID | None = None
    waste_reason: WasteReason | None = None
    reverses_event_id: uuid.UUID | None = None
    note: str | None = Field(None, max_length=1000)
    client_device_id: str | None = Field(None, max_length=100)
    # STOCK_IN only: creates or reuses the batch.
    batch_number: str | None = Field(None, max_length=100)
    expiry_date: date | None = None
    unit_cost_kobo: int | None = Field(None, le=10**15)
    supplier_id: uuid.UUID | None = None


class BulkIn(BaseModel):
    # Raw on purpose: each event is validated on its own (BE-API-11, BE-SYNC-01).
    events: list[Any] = Field(max_length=200)


class EventOut(ORMModel):
    id: uuid.UUID
    facility_id: uuid.UUID
    type: EventType
    item_id: uuid.UUID
    batch_id: uuid.UUID | None
    quantity: int
    department_id: uuid.UUID | None
    to_department_id: uuid.UUID | None
    waste_reason: WasteReason | None
    reverses_event_id: uuid.UUID | None
    delta_sign: int | None
    group_id: uuid.UUID | None
    note: str | None
    occurred_at: UTCDateTime
    recorded_at: UTCDateTime
    user_id: uuid.UUID
    source: str
    client_device_id: str | None
    status: Status
    reject_reason: str | None
    warnings: list[str]
    clock_skew: bool
    waste_value_kobo: int | None = None


class EventsOut(BaseModel):
    events: list[EventOut]


class BulkResult(BaseModel):
    id: uuid.UUID | None  # None when the event's id could not be read
    status: Status
    reject_reason: str | None


class BulkOut(BaseModel):
    results: list[BulkResult]


class ReverseIn(BaseModel):
    note: str = Field(min_length=1, max_length=1000)

    @field_validator("note")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("note must not be blank")
        return v.strip()
