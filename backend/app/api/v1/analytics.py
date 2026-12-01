"""BE-API-20…23 analytics (all roles, tenant-scoped) and BE-API-31 dashboard config."""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import AnyRole
from app.core.errors import AppError
from app.models.user import User
from app.schemas.analytics import (
    DashboardConfig,
    ExpiryRiskOut,
    SummaryOut,
    TrendOut,
    WasteOut,
)
from app.services import analytics
from app.services.analytics import Interval, Period, WasteGroup

router = APIRouter(tags=["analytics"])
RISK_WINDOWS = (30, 60, 90)  # BE-API-23
MAX_TREND_PERIODS = 1_000  # about 19 years of weeks (BE-API-22)


def period_params(start: date = Query(alias="from", description="First Lagos date"),
                  end: date = Query(alias="to", description="Last Lagos date (inclusive)")
                  ) -> Period:
    if start > end:
        raise AppError("VALIDATION_ERROR", "from must be on or before to", status=422,
                       details={"fields": [{"field": "from",
                                            "message": "must be on or before to"}]})
    return Period(start, end)


@router.get("/analytics/summary", response_model=SummaryOut)
async def get_summary(period: Period = Depends(period_params), user: User = AnyRole,
                      db: AsyncSession = Depends(get_db)):
    return await analytics.summary(db, user.facility_id, period)


@router.get("/analytics/waste", response_model=WasteOut)
async def get_waste(group_by: WasteGroup, period: Period = Depends(period_params),
                    user: User = AnyRole, db: AsyncSession = Depends(get_db)):
    data = await analytics.waste_breakdown(db, user.facility_id, period, group_by)
    return {"group_by": group_by, "from": period.start, "to": period.end, "data": data}


@router.get("/analytics/trend", response_model=TrendOut)
async def get_trend(interval: Interval, period: Period = Depends(period_params),
                    user: User = AnyRole, db: AsyncSession = Depends(get_db)):
    if analytics.bucket_count(period, interval) > MAX_TREND_PERIODS:
        raise AppError("VALIDATION_ERROR",
                       f"A trend can have at most {MAX_TREND_PERIODS} periods; "
                       "shorten the range or use interval=month", status=422,
                       details={"fields": [{"field": "to", "message": "range too long"}]})
    data = await analytics.trend(db, user.facility_id, period, interval)
    return {"interval": interval, "from": period.start, "to": period.end, "data": data}


@router.get("/analytics/expiry-risk", response_model=ExpiryRiskOut)
async def get_expiry_risk(days: int = Query(30, description="30, 60 or 90"),
                          user: User = AnyRole, db: AsyncSession = Depends(get_db)):
    if days not in RISK_WINDOWS:
        raise AppError("VALIDATION_ERROR", "days must be 30, 60 or 90", status=422,
                       details={"fields": [{"field": "days",
                                            "message": "must be 30, 60 or 90"}]})
    data = await analytics.expiry_risk(db, user.facility_id, days)
    return {"days": days, "data": data,
            "total_at_risk_value_kobo": sum(r["at_risk_value_kobo"] for r in data)}


@router.get("/config/dashboard", response_model=DashboardConfig)
async def get_dashboard_config(user: User = AnyRole):
    return {"embed_url": get_settings().dashboard_embed_url or None}
