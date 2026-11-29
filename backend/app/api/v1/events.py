"""BE-API-10..13: log events (single and bulk), list history, reverse."""
import logging
import uuid
from datetime import UTC, date, datetime, time, timedelta

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.deps import AnyRole, require_role
from app.core.errors import AppError
from app.core.pagination import PageParams, keyset_page
from app.models.event import StockEvent
from app.models.user import User
from app.schemas.events import (
    BulkIn,
    BulkOut,
    BulkResult,
    EventIn,
    EventOut,
    EventsOut,
    EventType,
    ReverseIn,
    Status,
)
from app.services.ledger import LAGOS, Actor, apply_event, reversal_problem, waste_values

router = APIRouter(tags=["events"])
log = logging.getLogger(__name__)
CanLog = Depends(require_role("admin", "logger"))

_REVERSAL_ERRORS = {
    "NOT_FOUND": (404, "Event not found"),
    "FORBIDDEN": (403, "Only the person who logged this event or an admin can reverse it"),
    "ALREADY_REVERSED": (409, "This event has already been reversed"),
    "REVERSAL_WINDOW_CLOSED": (409, "Events can only be reversed within 30 days"),
    "INSUFFICIENT_STOCK": (409, "Reversing this event would make stock negative"),
    "VALIDATION_ERROR": (422, "This event cannot be reversed"),
}


def _actor(user: User) -> Actor:
    return Actor(user_id=user.id, facility_id=user.facility_id, role=user.role)


async def serialize(db: AsyncSession, events: list[StockEvent]) -> list[EventOut]:
    values = await waste_values(db, events)
    return [EventOut.model_validate(e).model_copy(update={"waste_value_kobo": values.get(e.id)})
            for e in events]


@router.post("/events", status_code=201, response_model=EventsOut)
async def log_event(body: EventIn, response: Response, user: User = CanLog,
                    db: AsyncSession = Depends(get_db)):
    result = await apply_event(db, _actor(user), body)
    await db.commit()
    if result.replayed:
        response.status_code = 200  # BE-RULE-06: stored result, nothing new created
    return EventsOut(events=await serialize(db, result.events))


@router.post("/events/bulk", response_model=BulkOut)
async def log_events_bulk(body: BulkIn, user: User = CanLog, db: AsyncSession = Depends(get_db)):
    actor = _actor(user)
    results: dict[int, BulkResult] = {}
    # Applied in occurred_at order (BE-RULE-07); results returned in input order.
    order = sorted(range(len(body.events)), key=lambda i: body.events[i].occurred_at)
    for i in order:
        data = body.events[i]
        try:
            result = await apply_event(db, actor, data)
            await db.commit()  # each event commits on its own (BE-SYNC-07)
            first = result.events[0]
            results[i] = BulkResult(id=data.id, status=first.status,
                                    reject_reason=first.reject_reason)
        except AppError as exc:
            await db.rollback()
            results[i] = BulkResult(id=data.id, status="REJECTED", reject_reason=exc.code)
        except Exception:
            await db.rollback()
            log.exception("bulk event %s failed", data.id)
            results[i] = BulkResult(id=data.id, status="REJECTED", reject_reason="INTERNAL_ERROR")
    return BulkOut(results=[results[i] for i in range(len(body.events))])


def _start(value: date | datetime) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    return datetime.combine(value, time.min, tzinfo=LAGOS)  # a date is a Lagos day


def _end(value: date | datetime) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    return datetime.combine(value + timedelta(days=1), time.min, tzinfo=LAGOS)


@router.get("/events")
async def list_events(
    item_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    type: EventType | None = None,
    from_: date | datetime | None = Query(None, alias="from"),
    to: date | datetime | None = None,
    user_id: uuid.UUID | None = None,
    status: Status | None = None,
    page: PageParams = Depends(),
    user: User = AnyRole,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(StockEvent).where(StockEvent.facility_id == user.facility_id)
    if item_id:
        stmt = stmt.where(StockEvent.item_id == item_id)
    if department_id:
        stmt = stmt.where(or_(StockEvent.department_id == department_id,
                              StockEvent.to_department_id == department_id))
    if type:
        stmt = stmt.where(StockEvent.type == type)
    if status:
        stmt = stmt.where(StockEvent.status == status)
    if user_id:
        stmt = stmt.where(StockEvent.user_id == user_id)
    if from_:
        stmt = stmt.where(StockEvent.occurred_at >= _start(from_))
    if to:
        # A date includes the whole Lagos day; a datetime is an inclusive bound.
        is_day = isinstance(to, date) and not isinstance(to, datetime)
        stmt = stmt.where(StockEvent.occurred_at < _end(to) if is_day
                          else StockEvent.occurred_at <= _end(to))
    rows, next_cursor = await keyset_page(
        db, stmt, [StockEvent.occurred_at, StockEvent.id],
        [datetime.fromisoformat, uuid.UUID], page, descending=True)
    events = [row[0] for row in rows]
    return {"data": await serialize(db, events), "next_cursor": next_cursor}


@router.post("/events/{event_id}/reverse", status_code=201, response_model=EventOut)
async def reverse_event(event_id: uuid.UUID, body: ReverseIn, user: User = CanLog,
                        db: AsyncSession = Depends(get_db)):
    """BE-API-13 / BE-RULE-08."""
    actor = _actor(user)
    now = datetime.now(UTC)
    original = await db.get(StockEvent, event_id)
    problem = await reversal_problem(db, original, actor, body.note, now)
    if problem:
        status_code, message = _REVERSAL_ERRORS[problem]
        raise AppError(problem, message, status=status_code)
    data = EventIn(id=uuid.uuid4(), type="REVERSAL", item_id=original.item_id,
                   quantity=original.quantity, occurred_at=now,
                   reverses_event_id=original.id, note=body.note)
    result = await apply_event(db, actor, data, now=now)
    stored = result.events[0]
    if stored.status != "ACCEPTED":  # lost a race; re-checked under the item lock
        await db.rollback()
        status_code, message = _REVERSAL_ERRORS.get(stored.reject_reason, (409, "Conflict"))
        raise AppError(stored.reject_reason, message, status=status_code)
    await db.commit()
    return (await serialize(db, [stored]))[0]
