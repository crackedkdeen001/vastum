import uuid
from typing import Literal

from pydantic import BaseModel

from app.schemas.common import ORMModel, UTCDateTime

AlertType = Literal["LOW_STOCK", "NEAR_EXPIRY", "WASTE_SPIKE", "CONNECTION_FAILING",
                    "STOCK_CONFLICT"]


class AlertOut(ORMModel):
    id: uuid.UUID
    type: AlertType
    item_id: uuid.UUID | None
    connection_id: uuid.UUID | None
    message: str
    is_read: bool
    created_at: UTCDateTime
    updated_at: UTCDateTime


class AlertPatch(BaseModel):
    is_read: bool
