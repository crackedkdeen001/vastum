"""BE-API-24…27 and GET /ai/jobs/{id}."""
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class RecommendationOut(BaseModel):
    """BE-DM-10 plus item and department names (as vw_recommendations)."""
    id: uuid.UUID
    type: str
    item_id: uuid.UUID | None
    item_name: str | None
    department_id: uuid.UUID | None
    department_name: str | None
    title: str
    explanation: str
    evidence: dict
    estimated_saving_kobo: int | None
    status: str
    generated_at: datetime
    resolved_at: datetime | None


class RecommendationPage(BaseModel):
    data: list[RecommendationOut]
    next_cursor: str | None


class RecommendationPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["DONE", "DISMISSED"]


class AiRunOut(BaseModel):
    job_id: uuid.UUID
    status: str


class AiJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    trigger: str
    status: str
    as_of: date | None
    started_at: datetime
    finished_at: datetime | None
    items_forecast: int
    recommendations_created: int
    recommendations_updated: int
    explained_by_model: int
    error: str | None


class ForecastWeek(BaseModel):
    week_start: date
    forecast_qty: float


class UsageWeek(BaseModel):
    week_start: date
    usage_qty: int


class ForecastOut(BaseModel):
    item_id: uuid.UUID
    item_name: str
    method: str | None
    generated_at: datetime | None
    forecast: list[ForecastWeek]
    actual: list[UsageWeek]
