"""BE-API-37/38: admin review of alerts (BE-DM-11)."""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import AdminOnly
from app.core.errors import AppError
from app.core.pagination import PageParams, keyset_page
from app.models.alert import Alert
from app.models.user import User
from app.schemas.alerts import AlertOut, AlertPatch, AlertType

router = APIRouter(tags=["alerts"])


@router.get("/alerts")
async def list_alerts(is_read: bool | None = None, type: AlertType | None = None,
                      page: PageParams = Depends(), admin: User = AdminOnly,
                      db: AsyncSession = Depends(get_db)):
    stmt = select(Alert).where(Alert.facility_id == admin.facility_id)
    if is_read is not None:
        stmt = stmt.where(Alert.is_read == is_read)
    if type is not None:
        stmt = stmt.where(Alert.type == type)
    rows, next_cursor = await keyset_page(db, stmt, [Alert.created_at, Alert.id],
                                          [datetime.fromisoformat, uuid.UUID], page,
                                          descending=True)
    return {"data": [AlertOut.model_validate(r[0]) for r in rows], "next_cursor": next_cursor}


@router.patch("/alerts/{alert_id}", response_model=AlertOut)
async def update_alert(alert_id: uuid.UUID, body: AlertPatch, admin: User = AdminOnly,
                       db: AsyncSession = Depends(get_db)):
    alert = await db.get(Alert, alert_id)
    if alert is None or alert.facility_id != admin.facility_id:
        raise AppError("NOT_FOUND", "Alert not found", status=404)
    alert.is_read = body.is_read
    await db.commit()
    await db.refresh(alert)
    return AlertOut.model_validate(alert)
