"""BE-API-14/15: stock per item and per batch, derived from vw_stock_on_hand."""
import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import and_, func, literal, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import AnyRole
from app.core.errors import AppError
from app.core.pagination import PageParams, keyset_page
from app.models.catalogue import Item
from app.models.event import StockEvent
from app.models.user import User
from app.schemas.catalogue import Category
from app.schemas.stock import BatchRow, StockRow
from app.services.ledger import stock_on_hand

router = APIRouter(tags=["stock"])
_FAR_FUTURE = date(9999, 12, 31)


@router.get("/stock")
async def list_stock(
    item_id: uuid.UUID | None = None,
    category: Category | None = None,
    department_id: uuid.UUID | None = None,
    below_reorder: bool | None = None,
    page: PageParams = Depends(),
    user: User = AnyRole,
    db: AsyncSession = Depends(get_db),
):
    v = stock_on_hand.c
    per_item = (
        select(v.item_id,
               func.sum(v.on_hand).label("on_hand"),
               func.sum(v.value_kobo).label("value_kobo"),
               func.min(v.expiry_date).filter(v.on_hand > 0).label("earliest_expiry"))
        .where(v.facility_id == user.facility_id)
        .group_by(v.item_id)
        .subquery()
    )
    on_hand = func.coalesce(per_item.c.on_hand, 0)
    is_below = and_(Item.reorder_level.is_not(None), on_hand <= Item.reorder_level)
    stmt = (
        select(Item.id, Item.name, Item.category, Item.base_unit, Item.is_active,
               Item.reorder_level, on_hand.label("on_hand"),
               func.coalesce(per_item.c.value_kobo, 0).label("value_kobo"),
               per_item.c.earliest_expiry, is_below.label("below_reorder"))
        .outerjoin(per_item, per_item.c.item_id == Item.id)
        .where(Item.facility_id == user.facility_id)
    )
    if item_id:
        stmt = stmt.where(Item.id == item_id)
    if category:
        stmt = stmt.where(Item.category == category)
    if department_id:
        # On-hand is facility-wide; this filter means "items with activity in the department".
        active_here = select(StockEvent.item_id).where(
            StockEvent.facility_id == user.facility_id, StockEvent.status == "ACCEPTED",
            or_(StockEvent.department_id == department_id,
                StockEvent.to_department_id == department_id))
        stmt = stmt.where(Item.id.in_(active_here))
    if below_reorder is not None:
        stmt = stmt.where(is_below if below_reorder else not_(is_below))
    rows, next_cursor = await keyset_page(db, stmt, [func.lower(Item.name), Item.id],
                                          [str, uuid.UUID], page)
    data = [StockRow(item_id=r.id, name=r.name, category=r.category, base_unit=r.base_unit,
                     is_active=r.is_active, on_hand=r.on_hand, reorder_level=r.reorder_level,
                     below_reorder=bool(r.below_reorder), earliest_expiry=r.earliest_expiry,
                     value_kobo=r.value_kobo) for r in rows]
    return {"data": data, "next_cursor": next_cursor}


@router.get("/stock/{item_id}/batches")
async def list_batches(item_id: uuid.UUID, page: PageParams = Depends(), user: User = AnyRole,
                       db: AsyncSession = Depends(get_db)):
    item = await db.get(Item, item_id)
    if item is None or item.facility_id != user.facility_id:
        raise AppError("NOT_FOUND", "Item not found", status=404)
    v = stock_on_hand.c
    stmt = select(v.batch_id, v.batch_number, v.expiry_date, v.days_to_expiry, v.on_hand,
                  v.unit_cost_kobo, v.value_kobo, v.received_at).where(
        v.item_id == item_id, v.on_hand > 0)
    expiry_key = func.coalesce(v.expiry_date, literal(_FAR_FUTURE, v.expiry_date.type))
    rows, next_cursor = await keyset_page(
        db, stmt, [expiry_key, v.received_at, v.batch_id],
        [date.fromisoformat, datetime.fromisoformat, uuid.UUID], page)
    data = [BatchRow(batch_id=r.batch_id, batch_number=r.batch_number,
                     expiry_date=r.expiry_date, days_to_expiry=r.days_to_expiry,
                     on_hand=r.on_hand, unit_cost_kobo=r.unit_cost_kobo, value_kobo=r.value_kobo,
                     received_at=r.received_at) for r in rows]
    return {"data": data, "next_cursor": next_cursor}
