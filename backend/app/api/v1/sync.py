"""BE-SYNC-01/02: offline sync push and pull."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import AnyRole, require_role
from app.models.user import User
from app.schemas.catalogue import DepartmentOut, ItemOut, SupplierOut
from app.schemas.events import BulkOut
from app.schemas.sync import BatchSyncOut, PullOut, PushIn
from app.services.ledger import Actor, serialize_events
from app.services.sync import apply_batch, pull

router = APIRouter(tags=["sync"])
CanLog = Depends(require_role("admin", "logger"))


@router.post("/sync/push", response_model=BulkOut)
async def sync_push(body: PushIn, user: User = CanLog, db: AsyncSession = Depends(get_db)):
    # BE-AUTH-04: events are recorded against the authenticated pushing user.
    actor = Actor(user_id=user.id, facility_id=user.facility_id, role=user.role)
    return BulkOut(results=await apply_batch(db, actor, body.events, device_id=body.device_id))


@router.get("/sync/pull", response_model=PullOut)
async def sync_pull(since: str | None = Query(None, max_length=4000), user: User = AnyRole,
                    db: AsyncSession = Depends(get_db)):
    result = await pull(db, user.facility_id, since)
    return PullOut(
        items=[ItemOut.model_validate(r) for r in result["items"]],
        departments=[DepartmentOut.model_validate(r) for r in result["departments"]],
        suppliers=[SupplierOut.model_validate(r) for r in result["suppliers"]],
        batches=[BatchSyncOut.model_validate(r) for r in result["batches"]],
        stock_events=await serialize_events(db, result["stock_events"]),
        stock_snapshot=result["stock_snapshot"], batch_snapshot=result["batch_snapshot"],
        recommendations=result["recommendations"],
        cursor=result["cursor"], next_cursor=result["next_cursor"])
