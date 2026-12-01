"""BE-API-24…27: forecasts, recommendations, AI runs (plus GET /ai/jobs/{id})."""
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import AdminOnly, AnyRole
from app.core.errors import AppError
from app.core.pagination import PageParams
from app.models.ai import AiJob, Recommendation
from app.models.catalogue import Item
from app.models.user import User
from app.schemas.ai import (
    AiJobOut,
    AiRunOut,
    ForecastOut,
    RecommendationOut,
    RecommendationPage,
    RecommendationPatch,
)
from app.services import recommendations as service
from app.services.ai.job import claim_job, get_ai_trigger

router = APIRouter(tags=["ai"])

Status = Literal["OPEN", "DONE", "DISMISSED"]
Type = Literal["REORDER", "EXPIRY_RISK", "WASTE_ANOMALY", "OVERSTOCK"]


@router.get("/forecasts", response_model=ForecastOut)
async def get_forecast(item_id: uuid.UUID = Query(), user: User = AnyRole,
                       db: AsyncSession = Depends(get_db)):
    item = await db.get(Item, item_id)
    if item is None or item.facility_id != user.facility_id:
        raise AppError("NOT_FOUND", "Item not found", status=404)
    return await service.item_forecast(db, item)


@router.get("/recommendations", response_model=RecommendationPage)
async def list_recommendations(status: Status | None = None, type: Type | None = None,
                               page: PageParams = Depends(), user: User = AnyRole,
                               db: AsyncSession = Depends(get_db)):
    return await service.list_recommendations(db, user.facility_id, page, status=status,
                                              type_=type)


@router.patch("/recommendations/{rec_id}", response_model=RecommendationOut)
async def update_recommendation(rec_id: uuid.UUID, body: RecommendationPatch,
                                admin: User = AdminOnly, db: AsyncSession = Depends(get_db)):
    rec = await db.get(Recommendation, rec_id)
    if rec is None or rec.facility_id != admin.facility_id:
        raise AppError("NOT_FOUND", "Recommendation not found", status=404)
    rec.status, rec.resolved_at, rec.resolved_by = body.status, datetime.now(UTC), admin.id
    await db.commit()
    return await service.get_with_names(db, rec.id)


@router.post("/ai/run", response_model=AiRunOut)
async def run_now(admin: User = AdminOnly, db: AsyncSession = Depends(get_db),
                  trigger=Depends(get_ai_trigger)):
    job, started = await claim_job(db, admin.facility_id, "MANUAL", admin.id)
    if started:
        trigger(job.id)  # runs in the background; poll GET /ai/jobs/{id}
    return {"job_id": job.id, "status": job.status}


@router.get("/ai/jobs/{job_id}", response_model=AiJobOut)
async def get_job(job_id: uuid.UUID, user: User = AnyRole, db: AsyncSession = Depends(get_db)):
    job = await db.get(AiJob, job_id)
    if job is None or job.facility_id != user.facility_id:
        raise AppError("NOT_FOUND", "AI job not found", status=404)
    return job
