"""Reads for BE-API-24/25 and the sync pull: recommendations with names, forecasts."""
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import PageParams, keyset_page
from app.models.ai import Forecast, Recommendation
from app.models.catalogue import Department, Item

LAGOS = ZoneInfo("Africa/Lagos")
ACTUAL_WEEKS = 12


def _with_names() -> Select:
    return (select(Recommendation, Item.name.label("item_name"),
                   Department.name.label("department_name"))
            .outerjoin(Item, Item.id == Recommendation.item_id)
            .outerjoin(Department, Department.id == Recommendation.department_id))


def as_out(rec: Recommendation, item_name: str | None, department_name: str | None) -> dict:
    return {"id": rec.id, "type": rec.type, "item_id": rec.item_id, "item_name": item_name,
            "department_id": rec.department_id, "department_name": department_name,
            "title": rec.title, "explanation": rec.explanation, "evidence": rec.evidence,
            "estimated_saving_kobo": rec.estimated_saving_kobo, "status": rec.status,
            "generated_at": rec.generated_at, "resolved_at": rec.resolved_at}


async def list_recommendations(db: AsyncSession, facility_id: uuid.UUID, page: PageParams, *,
                               status: str | None, type_: str | None) -> dict:
    """Biggest saving first; recommendations without a saving (REORDER) last."""
    stmt = _with_names().where(Recommendation.facility_id == facility_id)
    if status:
        stmt = stmt.where(Recommendation.status == status)
    if type_:
        stmt = stmt.where(Recommendation.type == type_)
    rows, next_cursor = await keyset_page(
        db, stmt, [func.coalesce(Recommendation.estimated_saving_kobo, -1), Recommendation.id],
        [int, uuid.UUID], page, descending=True)
    return {"data": [as_out(r[0], r[1], r[2]) for r in rows], "next_cursor": next_cursor}


async def get_with_names(db: AsyncSession, rec_id: uuid.UUID) -> dict | None:
    row = (await db.execute(_with_names().where(Recommendation.id == rec_id))).first()
    return as_out(*row) if row else None


async def open_recommendations(db: AsyncSession, facility_id: uuid.UUID) -> list[dict]:
    """BE-SYNC-02: the facility's OPEN recommendations, for the pull's last page."""
    rows = await db.execute(_with_names().where(
        Recommendation.facility_id == facility_id, Recommendation.status == "OPEN")
        .order_by(func.coalesce(Recommendation.estimated_saving_kobo, -1).desc(),
                  Recommendation.id.desc()))
    return [as_out(*row) for row in rows]


async def item_forecast(db: AsyncSession, item: Item, now: datetime | None = None) -> dict:
    """BE-API-24: the stored forecast weeks and the last 12 complete weeks of usage."""
    rows = list(await db.scalars(select(Forecast).where(Forecast.item_id == item.id)
                                 .order_by(Forecast.week_start)))
    today = (now or datetime.now(UTC)).astimezone(LAGOS).date()
    this_week = today - timedelta(days=today.weekday())
    weeks = [this_week - timedelta(weeks=w) for w in range(ACTUAL_WEEKS, 0, -1)]
    used = dict((await db.execute(text(
        "SELECT week_start, usage_qty FROM vw_usage_weekly "
        "WHERE item_id = :i AND week_start >= :start AND week_start < :end"),
        {"i": item.id, "start": weeks[0], "end": this_week})).all())
    return {"item_id": item.id, "item_name": item.name,
            "method": rows[0].method if rows else None,
            "generated_at": rows[0].generated_at if rows else None,
            "forecast": [{"week_start": r.week_start, "forecast_qty": float(r.forecast_qty)}
                         for r in rows],
            "actual": [{"week_start": w, "usage_qty": int(used.get(w, 0))} for w in weeks]}
