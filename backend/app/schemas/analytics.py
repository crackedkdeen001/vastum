"""BE-API-20…23, 31 response shapes. Money is integer kobo; dates are Africa/Lagos dates."""
import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class _Period(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: date = Field(alias="from", serialization_alias="from")
    to: date


class SummaryOut(_Period):
    total_spend_kobo: int
    waste_value_kobo: int
    usage_value_kobo: int
    waste_rate: float = Field(description="Waste ÷ (usage + waste) value, as a fraction 0–1")
    expiry_loss_kobo: int
    stockout_events: int
    items_near_expiry: int = Field(description="Now, not for the period (DA-MET-06)")
    items_below_reorder: int = Field(description="Now, not for the period (DA-MET-07)")


class WasteRow(BaseModel):
    key: str | None
    label: str
    quantity: int
    value_kobo: int


class WasteOut(_Period):
    group_by: str
    data: list[WasteRow]


class TrendRow(BaseModel):
    period: date
    spend_kobo: int
    waste_value_kobo: int


class TrendOut(_Period):
    interval: str
    data: list[TrendRow]


class ExpiryRiskRow(BaseModel):
    batch_id: uuid.UUID
    batch_number: str
    item_id: uuid.UUID
    item_name: str
    category: str
    expiry_date: date
    days_to_expiry: int
    is_expired: bool
    on_hand: int
    unit_cost_kobo: int
    projected_use_before_expiry: int
    at_risk_qty: int
    at_risk_value_kobo: int


class ExpiryRiskOut(BaseModel):
    days: int
    total_at_risk_value_kobo: int
    data: list[ExpiryRiskRow]


class DashboardConfig(BaseModel):
    embed_url: str | None
