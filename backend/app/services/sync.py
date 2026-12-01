"""Offline sync (BE-SYNC): push shared with /events/bulk, and pull with a snapshot cursor.

Pull cursor
-----------
Rows get a sync_seq from a sequence when written, but transactions commit out of order:
a row can become visible *after* a client has already pulled past its sequence number.
So every synced row also stores the id of the transaction that wrote it (sync_xid), and the
cursor stores the Postgres snapshot taken at the previous pull. The next pull returns
  * rows with sync_seq above the previous high-water mark, plus
  * rows whose transaction was not yet visible in that snapshot (in flight at the time),
which delivers every change exactly once without depending on commit order.
"""
import base64
import binascii
import json
import logging
import re
import uuid
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.batch import Batch
from app.models.catalogue import Department, Item, Supplier
from app.models.event import StockEvent
from app.schemas.events import BulkResult, EventIn
from app.services.ledger import Actor, apply_event, stock_on_hand
from app.services.recommendations import open_recommendations

log = logging.getLogger("app.sync")

PAGE_SIZE = 1_000
FIRST_PULL_EVENT_WINDOW = timedelta(days=90)
_SNAPSHOT_RE = re.compile(r"^\d+:\d+:(\d+(,\d+)*)?$")


# ---- push (BE-SYNC-01, BE-API-11) ------------------------------------------

def _readable_id(raw: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(raw.get("id"))) if isinstance(raw, dict) else None
    except ValueError:
        return None


async def apply_batch(db: AsyncSession, actor: Actor, raw_events: list[Any],
                      device_id: str | None = None) -> list[BulkResult]:
    """Validate each event on its own, apply valid ones in occurred_at order, each in its
    own transaction (BE-SYNC-07). Results come back in input order."""
    results: dict[int, BulkResult] = {}
    valid: list[tuple[int, EventIn]] = []
    for i, raw in enumerate(raw_events):
        try:
            data = EventIn.model_validate(raw)
        except ValidationError:
            results[i] = BulkResult(id=_readable_id(raw), status="REJECTED",
                                    reject_reason="VALIDATION_ERROR")
            continue
        if device_id and not data.client_device_id:
            data = data.model_copy(update={"client_device_id": device_id})
        valid.append((i, data))

    for i, data in sorted(valid, key=lambda pair: pair[1].occurred_at):
        try:
            result = await apply_event(db, actor, data)
            await db.commit()
            first = result.events[0]
            results[i] = BulkResult(id=data.id, status=first.status,
                                    reject_reason=first.reject_reason)
        except AppError as exc:
            await db.rollback()
            results[i] = BulkResult(id=data.id, status="REJECTED", reject_reason=exc.code)
        except Exception:
            await db.rollback()
            log.exception("sync event %s failed", data.id)
            results[i] = BulkResult(id=data.id, status="REJECTED", reject_reason="INTERNAL_ERROR")
    return [results[i] for i in range(len(raw_events))]


# ---- pull cursor (BE-SYNC-02) ----------------------------------------------

@dataclass(frozen=True)
class Cursor:
    ps: str | None = None   # snapshot of the previous completed pull (None = first pull)
    pq: int = 0             # sync_seq high-water mark at that pull
    ss: str | None = None   # snapshot of the pull in progress (set while paging)
    hw: int = 0             # high-water mark of the pull in progress
    q: int = 0              # last sync_seq returned in the pull in progress
    w: str | None = None    # first pull only: events since this time

    def encode(self) -> str:
        raw = json.dumps({"v": 1, **asdict(self)}, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _invalid_cursor() -> AppError:
    return AppError("VALIDATION_ERROR", "Invalid sync cursor", status=422,
                    details={"field": "since"})


def decode_cursor(value: str) -> Cursor:
    try:
        data = json.loads(base64.urlsafe_b64decode((value + "=" * (-len(value) % 4)).encode()))
        if not isinstance(data, dict) or data.pop("v", None) != 1:
            raise ValueError("version")
        cursor = Cursor(**data)
        for snap in (cursor.ps, cursor.ss):
            if snap is not None and not (isinstance(snap, str) and _SNAPSHOT_RE.match(snap)):
                raise ValueError("snapshot")
        for n in (cursor.pq, cursor.hw, cursor.q):
            if not isinstance(n, int) or isinstance(n, bool) or n < 0:
                raise ValueError("number")
        if cursor.w is not None:
            datetime.fromisoformat(cursor.w)
        return cursor
    except (ValueError, TypeError, binascii.Error, json.JSONDecodeError) as exc:
        raise _invalid_cursor() from exc


# ---- pull ------------------------------------------------------------------

_SYNCED = (("items", Item), ("departments", Department), ("suppliers", Supplier),
           ("batches", Batch), ("stock_events", StockEvent))


def _changed_since(model, cursor: Cursor):
    """Rows the previous pull did not deliver: newer sequence numbers, or written by a
    transaction that was still in flight when the previous snapshot was taken."""
    if cursor.ps is None:
        return None
    table = model.__tablename__
    in_flight = text(
        f"({table}.sync_xid >= pg_snapshot_xmin(CAST(:ps AS pg_snapshot))"
        f" AND NOT pg_visible_in_snapshot({table}.sync_xid, CAST(:ps AS pg_snapshot))"
        # Rows of the current transaction are visible to it but never "visible in" its own
        # snapshot. A pull runs read-only in production; this only matters in tests.
        f" AND {table}.sync_xid IS DISTINCT FROM pg_current_xact_id_if_assigned())"
    ).bindparams(ps=cursor.ps)
    return or_(model.sync_seq > cursor.pq, in_flight)


async def _high_water(db: AsyncSession, facility_id: uuid.UUID) -> int:
    values = [await db.scalar(select(func.max(m.sync_seq)).where(m.facility_id == facility_id))
              for _, m in _SYNCED]
    return max([v for v in values if v is not None], default=0)


async def pull(db: AsyncSession, facility_id: uuid.UUID, since: str | None,
               now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    if since is None:
        cursor = Cursor(w=(now - FIRST_PULL_EVENT_WINDOW).isoformat())
    else:
        cursor = decode_cursor(since)
    if cursor.ss is None:  # a new pull: take the snapshot first, then the high-water mark
        snapshot = await db.scalar(text("SELECT pg_current_snapshot()::text"))
        cursor = replace(cursor, ss=snapshot, hw=await _high_water(db, facility_id), q=0)

    found: list[tuple[int, str, Any]] = []
    for key, model in _SYNCED:
        conditions = [model.facility_id == facility_id, model.sync_seq > cursor.q]
        if (changed := _changed_since(model, cursor)) is not None:
            conditions.append(changed)
        if model is StockEvent and cursor.w is not None:
            conditions.append(StockEvent.occurred_at >= datetime.fromisoformat(cursor.w))
        rows = await db.scalars(select(model).where(and_(*conditions))
                                .order_by(model.sync_seq).limit(PAGE_SIZE + 1))
        found += [(row.sync_seq, key, row) for row in rows]
    found.sort(key=lambda entry: entry[0])

    more = len(found) > PAGE_SIZE
    page = found[:PAGE_SIZE]
    grouped: dict[str, list] = {key: [] for key, _ in _SYNCED}
    for _, key, row in page:
        grouped[key].append(row)

    if more:
        next_cursor = replace(cursor, q=page[-1][0]).encode()
        return {**grouped, "stock_snapshot": None, "batch_snapshot": None,
                "recommendations": None, "cursor": next_cursor, "next_cursor": next_cursor}
    final = Cursor(ps=cursor.ss, pq=max(cursor.hw, cursor.pq))
    return {**grouped, **await _snapshots(db, facility_id),
            "recommendations": await open_recommendations(db, facility_id),
            "cursor": final.encode(), "next_cursor": None}


async def _snapshots(db: AsyncSession, facility_id: uuid.UUID) -> dict:
    v = stock_on_hand.c
    per_item = (select(v.item_id, func.sum(v.on_hand).label("on_hand"),
                       func.sum(v.value_kobo).label("value_kobo"),
                       func.min(v.expiry_date).filter(v.on_hand > 0).label("earliest_expiry"))
                .where(v.facility_id == facility_id).group_by(v.item_id).subquery())
    items = await db.execute(
        select(Item.id, func.coalesce(per_item.c.on_hand, 0),
               func.coalesce(per_item.c.value_kobo, 0), per_item.c.earliest_expiry)
        .outerjoin(per_item, per_item.c.item_id == Item.id)
        .where(Item.facility_id == facility_id).order_by(func.lower(Item.name), Item.id))
    batches = await db.execute(
        select(v.batch_id, v.item_id, v.on_hand)
        .where(v.facility_id == facility_id, v.on_hand != 0)
        .order_by(v.item_id, func.coalesce(v.expiry_date, datetime.max.date()), v.batch_id))
    return {
        "stock_snapshot": [{"item_id": i, "on_hand": oh, "value_kobo": val,
                            "earliest_expiry": exp} for i, oh, val, exp in items],
        "batch_snapshot": [{"batch_id": b, "item_id": i, "on_hand": oh}
                           for b, i, oh in batches],
    }
