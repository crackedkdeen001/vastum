"""The stock ledger: BE-RULE-01..06 and 08. The only place stock rules live.

API events, bulk, sync push (Phase 3), import (Phase 7), DB link (Phase 8) and the seed
generator all go through `apply_event`, so every path validates the same way.

On-hand is never stored. It is derived from ACCEPTED events (net of reversals) through the
`ledger_effective_event` / `vw_stock_on_hand` views created in migration 0002.
"""
import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Column, Date, DateTime, Integer, MetaData, Table, func, select, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.alert import Alert
from app.models.batch import Batch
from app.models.catalogue import Department, Item, Supplier
from app.models.event import StockEvent
from app.schemas.events import EventIn, EventOut

log = logging.getLogger("app.ledger")

LAGOS = ZoneInfo("Africa/Lagos")
REVERSAL_WINDOW = timedelta(days=30)
CLOCK_SKEW_TOLERANCE = timedelta(minutes=5)  # BE-SYNC-06
_FAR_FUTURE = date(9999, 12, 31)

# Read-only handle on the view (kept off Base.metadata so Alembic never manages it).
stock_on_hand = Table(
    "vw_stock_on_hand", MetaData(),
    Column("facility_id", UUID(as_uuid=True)),
    Column("item_id", UUID(as_uuid=True)),
    Column("batch_id", UUID(as_uuid=True)),
    Column("batch_number"),
    Column("expiry_date", Date),
    Column("unit_cost_kobo", Integer),
    Column("received_at", DateTime(timezone=True)),
    Column("on_hand", Integer),
    Column("value_kobo", Integer),
    Column("days_to_expiry", Integer),
)


@dataclass(frozen=True)
class Actor:
    """Who is logging. Plain values (not an ORM row) so they survive a rollback."""
    user_id: uuid.UUID
    facility_id: uuid.UUID
    role: str


@dataclass
class LedgerResult:
    events: list[StockEvent]
    replayed: bool = False


@dataclass
class _Rejection(Exception):
    code: str
    # Field values to store on the rejected row (e.g. clear an invalid reference).
    overrides: dict[str, Any] = field(default_factory=dict)


@dataclass
class _BatchBalance:
    batch_id: uuid.UUID
    expiry_date: date | None
    received_at: datetime
    on_hand: int


def lagos_today(now: datetime) -> date:
    return now.astimezone(LAGOS).date()


# ---- queries ---------------------------------------------------------------

async def _lock_item(db: AsyncSession, item_id: uuid.UUID) -> None:
    """Serialise validate-then-insert per item so two requests cannot spend the same stock."""
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                     {"k": str(item_id)})


async def _stored(db: AsyncSession, facility_id: uuid.UUID,
                  event_id: uuid.UUID) -> list[StockEvent] | None:
    """BE-RULE-06: the stored result for an id (all parts if it was split)."""
    first = await db.get(StockEvent, event_id)
    if first is None:
        return None
    if first.facility_id != facility_id:
        raise AppError("VALIDATION_ERROR", "This event id is already in use", status=409,
                       details={"field": "id"})
    if first.group_id is None:
        return [first]
    parts = await db.scalars(select(StockEvent).where(StockEvent.group_id == first.group_id)
                             .order_by(StockEvent.sync_seq))
    return list(parts)


_BALANCES_AS_OF = text("""
    SELECT b.id, b.expiry_date, b.received_at,
           COALESCE((SELECT SUM(e.signed_qty) FROM ledger_effective_event e
                     WHERE e.batch_id = b.id AND e.occurred_at <= :as_of), 0) AS on_hand
    FROM batch b
    WHERE b.item_id = :item_id AND b.received_at <= :as_of
    ORDER BY COALESCE(b.expiry_date, DATE '9999-12-31'), b.received_at, b.id
""")

_BATCH_ON_HAND_AS_OF = text("""
    SELECT COALESCE(SUM(signed_qty), 0) FROM ledger_effective_event
    WHERE batch_id = :batch_id AND occurred_at <= :as_of
""")

# Lowest running balance of a batch from a point in time onwards (BE-RULE-07).
_MIN_BALANCE_FROM = text("""
    SELECT MIN(running) FROM (
        SELECT occurred_at,
               SUM(signed_qty) OVER (ORDER BY occurred_at, sync_seq
                                     ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running
        FROM ledger_effective_event WHERE batch_id = :batch_id
    ) s
    WHERE occurred_at >= :since
""")


async def batch_balances(db: AsyncSession, item_id: uuid.UUID,
                         as_of: datetime) -> list[_BatchBalance]:
    """Batches of the item that existed at `as_of`, with on-hand at that moment, in FEFO then
    FIFO order (BE-RULE-03, BE-RULE-07)."""
    rows = await db.execute(_BALANCES_AS_OF, {"item_id": item_id, "as_of": as_of})
    return [_BatchBalance(*row) for row in rows]


async def batch_on_hand(db: AsyncSession, batch_id: uuid.UUID, as_of: datetime) -> int:
    value = await db.scalar(_BATCH_ON_HAND_AS_OF, {"batch_id": batch_id, "as_of": as_of})
    return int(value or 0)


class BalanceCache:
    """In-memory copy of each touched item's batches and effective events, for bulk work
    (file import). Loaded once per item, then kept current as events are applied, so a
    big import does not re-add every item's history in the database for every row.

    It only changes where balances are read from: the rules in the handlers below are the
    same for every caller (tests/ledger/test_balance_cache.py checks the results match).
    """

    def __init__(self) -> None:
        self._batches: dict[uuid.UUID, dict[uuid.UUID, tuple[date | None, datetime]]] = {}
        # item -> [(occurred_at, sync_seq, batch_id, signed_qty, event_id)]
        self._events: dict[uuid.UUID, list[tuple]] = {}

    async def _load(self, db: AsyncSession, item_id: uuid.UUID) -> None:
        if item_id in self._events:
            return
        batches = await db.execute(select(Batch.id, Batch.expiry_date, Batch.received_at)
                                   .where(Batch.item_id == item_id))
        self._batches[item_id] = {b: (exp, rec) for b, exp, rec in batches}
        events = await db.execute(text(
            "SELECT occurred_at, sync_seq, batch_id, signed_qty, id FROM ledger_effective_event"
            " WHERE item_id = :item AND batch_id IS NOT NULL"), {"item": item_id})
        self._events[item_id] = [tuple(row) for row in events]

    async def balances(self, db: AsyncSession, item_id: uuid.UUID,
                       as_of: datetime) -> list["_BatchBalance"]:
        await self._load(db, item_id)
        totals: dict[uuid.UUID, int] = {}
        for occurred, _, batch_id, qty, _ in self._events[item_id]:
            if occurred <= as_of:
                totals[batch_id] = totals.get(batch_id, 0) + qty
        found = [_BatchBalance(b, exp, rec, totals.get(b, 0))
                 for b, (exp, rec) in self._batches[item_id].items() if rec <= as_of]
        return sorted(found, key=lambda x: (x.expiry_date or _FAR_FUTURE, x.received_at,
                                            x.batch_id))

    async def on_hand(self, db: AsyncSession, item_id: uuid.UUID, batch_id: uuid.UUID,
                      as_of: datetime) -> int:
        await self._load(db, item_id)
        return sum(qty for occurred, _, b, qty, _ in self._events[item_id]
                   if b == batch_id and occurred <= as_of)

    async def min_running_from(self, db: AsyncSession, item_id: uuid.UUID,
                               batch_id: uuid.UUID, since: datetime) -> int | None:
        await self._load(db, item_id)
        running, lowest = 0, None
        for occurred, _, b, qty, _ in sorted(e for e in self._events[item_id]
                                             if e[2] == batch_id):
            running += qty
            if occurred >= since:
                lowest = running if lowest is None else min(lowest, running)
        return lowest

    def add_batch(self, batch: Batch) -> None:
        if batch.item_id in self._batches:
            self._batches[batch.item_id][batch.id] = (batch.expiry_date, batch.received_at)

    def record(self, item_id: uuid.UUID, events: list[StockEvent]) -> None:
        if item_id not in self._events:
            return
        rows = self._events[item_id]
        for e in events:
            if e.status != "ACCEPTED":
                continue
            if e.type == "REVERSAL":  # the reversed event stops counting
                rows[:] = [r for r in rows if r[4] != e.reverses_event_id]
            elif e.batch_id is not None:
                rows.append((e.occurred_at, e.sync_seq, e.batch_id, signed_quantity(e), e.id))


async def _reversed_already(db: AsyncSession, event_id: uuid.UUID) -> bool:
    found = await db.scalar(select(StockEvent.id).where(
        StockEvent.reverses_event_id == event_id, StockEvent.status == "ACCEPTED"))
    return found is not None


def signed_quantity(event: StockEvent) -> int:
    """Direction of an event's effect on its batch (mirrors ledger_effective_event)."""
    return {
        "STOCK_IN": event.quantity,
        "USAGE": -event.quantity,
        "WASTE": -event.quantity,
        "COUNT_ADJUST": (event.delta_sign or 1) * event.quantity,
    }.get(event.type, 0)


# ---- validation helpers ----------------------------------------------------

async def _own_active(db: AsyncSession, model, row_id: uuid.UUID, facility_id: uuid.UUID,
                      event_field: str | None):
    """`event_field` is the stock_event column holding this reference, if it has one."""
    row = await db.get(model, row_id)
    if row is None or row.facility_id != facility_id:
        # Unknown or another facility's: do not store the foreign id (tenancy).
        raise _Rejection("INVALID_REFERENCE", {event_field: None} if event_field else {})
    if not row.is_active:
        raise _Rejection("INVALID_REFERENCE")
    return row


async def _own_batch(db: AsyncSession, batch_id: uuid.UUID, item: Item) -> Batch:
    batch = await db.get(Batch, batch_id)
    if batch is None or batch.facility_id != item.facility_id or batch.item_id != item.id:
        raise _Rejection("INVALID_REFERENCE", {"batch_id": None})
    return batch


def _allocate(balances: list[_BatchBalance], quantity: int) -> list[tuple[uuid.UUID, int]]:
    """Take `quantity` from batches in the given order. Raises if there is not enough."""
    available = sum(b.on_hand for b in balances if b.on_hand > 0)
    if available < quantity:
        raise _Rejection("INSUFFICIENT_STOCK")
    parts, remaining = [], quantity
    for b in balances:
        if remaining == 0:
            break
        if b.on_hand <= 0:
            continue
        take = min(b.on_hand, remaining)
        parts.append((b.batch_id, take))
        remaining -= take
    return parts


def _event(base: dict[str, Any], **overrides) -> StockEvent:
    return StockEvent(**{**base, "status": "ACCEPTED", **overrides})


def _split(base: dict[str, Any], parts: list[tuple[uuid.UUID, int]], **extra) -> list[StockEvent]:
    """BE-RULE-03: one event per batch sharing a group_id. The first part keeps the client id;
    the others get ids derived from it, so a replayed push yields the same rows."""
    if len(parts) == 1:
        batch_id, qty = parts[0]
        return [_event(base, batch_id=batch_id, quantity=qty, **extra)]
    group = base["id"]
    return [
        _event(base, id=group if i == 0 else uuid.uuid5(group, f"part-{i}"), group_id=group,
               batch_id=batch_id, quantity=qty, **extra)
        for i, (batch_id, qty) in enumerate(parts)
    ]


# ---- handlers per event type -----------------------------------------------

@dataclass
class _Ctx:
    db: AsyncSession
    actor: Actor
    data: EventIn
    item: Item
    base: dict[str, Any]
    now: datetime
    cache: BalanceCache | None = None

    async def balances(self, as_of: datetime) -> list[_BatchBalance]:
        if self.cache is not None:
            return await self.cache.balances(self.db, self.item.id, as_of)
        return await batch_balances(self.db, self.item.id, as_of)

    async def on_hand(self, batch_id: uuid.UUID, as_of: datetime) -> int:
        if self.cache is not None:
            return await self.cache.on_hand(self.db, self.item.id, batch_id, as_of)
        return await batch_on_hand(self.db, batch_id, as_of)


async def _stock_in(ctx: _Ctx) -> list[StockEvent]:
    db, data, item = ctx.db, ctx.data, ctx.item
    if data.batch_id is not None:
        batch = await _own_batch(db, data.batch_id, item)
    elif data.batch_number:
        batch = await db.scalar(select(Batch).where(
            Batch.facility_id == item.facility_id, Batch.item_id == item.id,
            Batch.batch_number == data.batch_number))
    else:
        raise _Rejection("VALIDATION_ERROR")
    if data.supplier_id is not None:
        await _own_active(db, Supplier, data.supplier_id, item.facility_id, None)
    if batch is None:
        if item.category == "drug" and data.expiry_date is None:
            raise _Rejection("EXPIRY_REQUIRED")
        if data.unit_cost_kobo is None or data.unit_cost_kobo < 0:
            raise _Rejection("VALIDATION_ERROR")
        batch = Batch(facility_id=item.facility_id, item_id=item.id,
                      batch_number=data.batch_number, expiry_date=data.expiry_date,
                      unit_cost_kobo=data.unit_cost_kobo, supplier_id=data.supplier_id,
                      received_at=data.occurred_at)
        db.add(batch)
        await db.flush()
        if ctx.cache is not None:
            ctx.cache.add_batch(batch)
    # A reused batch keeps its own expiry and cost.
    warnings = []
    if batch.expiry_date is not None and batch.expiry_date < lagos_today(data.occurred_at):
        warnings.append("EXPIRED_ON_ARRIVAL")  # BE-RULE-05: warning only
    return [_event(ctx.base, batch_id=batch.id, warnings=warnings)]


async def _usage_or_waste(ctx: _Ctx) -> list[StockEvent]:
    db, data, item = ctx.db, ctx.data, ctx.item
    if data.type == "WASTE" and data.waste_reason is None:
        raise _Rejection("REASON_REQUIRED")
    if data.batch_id is not None:
        batch = await _own_batch(db, data.batch_id, item)
        if await ctx.on_hand(batch.id, data.occurred_at) < data.quantity:
            raise _Rejection("INSUFFICIENT_STOCK", {"batch_id": batch.id})
        return [_event(ctx.base, batch_id=batch.id)]
    balances = await ctx.balances(data.occurred_at)
    if data.type == "USAGE":
        # Expired stock must not be issued to patients; WASTE can still write it off.
        today = lagos_today(data.occurred_at)  # expired as of the event, not today
        balances = [b for b in balances if b.expiry_date is None or b.expiry_date >= today]
    return _split(ctx.base, _allocate(balances, data.quantity))


async def _count_adjust(ctx: _Ctx) -> list[StockEvent]:
    """BE-RULE-02: quantity carries the counted amount; store the signed difference."""
    db, data, item = ctx.db, ctx.data, ctx.item
    counted = data.quantity
    if data.batch_id is not None:
        batch = await _own_batch(db, data.batch_id, item)
        diff = counted - await ctx.on_hand(batch.id, data.occurred_at)
        return [_event(ctx.base, batch_id=batch.id, quantity=abs(diff),
                       delta_sign=-1 if diff < 0 else 1)]

    balances = await ctx.balances(data.occurred_at)
    on_hand = sum(b.on_hand for b in balances)
    diff = counted - on_hand
    if diff == 0:
        events = [_event(ctx.base, batch_id=None, quantity=0, delta_sign=1)]
    elif diff < 0:
        events = _split(ctx.base, _allocate(balances, -diff), delta_sign=-1)
    else:
        if not balances:
            raise _Rejection("VALIDATION_ERROR")  # nothing to add the surplus to; log a Stock In
        newest = max(balances, key=lambda b: (b.received_at, b.batch_id))
        events = [_event(ctx.base, batch_id=newest.batch_id, quantity=diff, delta_sign=1)]
    log.info(
        "item-level count applied: event=%s item=%s counted=%d on_hand=%d difference=%+d "
        "batches=%s", data.id, item.id, counted, on_hand, diff,
        [(str(e.batch_id), (e.delta_sign or 1) * e.quantity) for e in events])
    return events


async def _transfer(ctx: _Ctx) -> list[StockEvent]:
    data = ctx.data
    if (data.department_id is None or data.to_department_id is None
            or data.department_id == data.to_department_id):
        raise _Rejection("VALIDATION_ERROR")
    on_hand = sum(b.on_hand for b in await ctx.balances(data.occurred_at))
    if data.quantity > on_hand:
        raise _Rejection("INSUFFICIENT_STOCK")
    return [_event(ctx.base, batch_id=None)]


async def reversal_problem(db: AsyncSession, original: StockEvent | None, actor: Actor,
                           note: str | None, now: datetime,
                           as_of: datetime | None = None) -> str | None:
    """BE-RULE-08 checks. Returns an error code, or None when the reversal is allowed.

    `as_of` is when the reversal happened (defaults to now) for the stock check."""
    if original is None or original.facility_id != actor.facility_id:
        return "NOT_FOUND"
    if original.type == "REVERSAL" or original.status != "ACCEPTED":
        return "VALIDATION_ERROR"
    if actor.role != "admin" and original.user_id != actor.user_id:
        return "FORBIDDEN"
    if await _reversed_already(db, original.id):
        return "ALREADY_REVERSED"
    if now - original.occurred_at > REVERSAL_WINDOW:
        return "REVERSAL_WINDOW_CLOSED"
    if not note or not note.strip():
        return "VALIDATION_ERROR"
    effect = signed_quantity(original)
    if (effect > 0 and original.batch_id is not None
            and await batch_on_hand(db, original.batch_id, as_of or now) < effect):
        return "INSUFFICIENT_STOCK"
    return None


async def _reversal(ctx: _Ctx) -> list[StockEvent]:
    data = ctx.data
    if data.reverses_event_id is None:
        raise _Rejection("VALIDATION_ERROR")
    original = await ctx.db.get(StockEvent, data.reverses_event_id)
    problem = await reversal_problem(ctx.db, original, ctx.actor, data.note, ctx.now,
                                     data.occurred_at)
    if problem == "NOT_FOUND" or (original is not None and original.item_id != ctx.item.id):
        raise _Rejection("INVALID_REFERENCE", {"reverses_event_id": None})
    if problem:
        raise _Rejection(problem)
    return [_event(ctx.base, batch_id=original.batch_id, quantity=original.quantity,
                   department_id=original.department_id,
                   to_department_id=original.to_department_id)]


_HANDLERS = {
    "STOCK_IN": _stock_in,
    "USAGE": _usage_or_waste,
    "WASTE": _usage_or_waste,
    "COUNT_ADJUST": _count_adjust,
    "TRANSFER": _transfer,
    "REVERSAL": _reversal,
}


# ---- entry point -----------------------------------------------------------

async def apply_event(db: AsyncSession, actor: Actor, data: EventIn, *,
                      source: str = "MANUAL", now: datetime | None = None,
                      lock: bool = True,
                      balance_cache: BalanceCache | None = None,
                      known_new: bool = False) -> LedgerResult:
    """Validate and store one event (possibly split). The caller commits.

    Raises AppError(INVALID_REFERENCE, 422) without storing anything when the item is
    unknown or belongs to another facility. Every other problem is stored as a REJECTED row.
    """
    now = now or datetime.now(UTC)
    # known_new: the caller already checked the id in bulk (file import). The primary key
    # still refuses a duplicate if one slips in concurrently.
    if not known_new and (stored := await _stored(db, actor.facility_id, data.id)):
        return LedgerResult(stored, replayed=True)
    clock_skew = data.occurred_at > now + CLOCK_SKEW_TOLERANCE
    if clock_skew:  # BE-SYNC-06: a device clock far ahead; use server time instead
        data = data.model_copy(update={"occurred_at": now})

    item = await db.get(Item, data.item_id)
    if item is None or item.facility_id != actor.facility_id:
        raise AppError("INVALID_REFERENCE", "Unknown item", status=422,
                       details={"field": "item_id"})
    if lock:  # dry runs (import preview) are rolled back and need no lock
        await _lock_item(db, item.id)
    if not known_new and (stored := await _stored(db, actor.facility_id, data.id)):
        return LedgerResult(stored, replayed=True)  # lost a race to a duplicate

    base: dict[str, Any] = {
        "id": data.id, "facility_id": actor.facility_id, "type": data.type,
        "item_id": item.id, "quantity": data.quantity, "note": data.note,
        "occurred_at": data.occurred_at, "user_id": actor.user_id, "source": source,
        "client_device_id": data.client_device_id,
        "department_id": data.department_id, "to_department_id": data.to_department_id,
        "waste_reason": data.waste_reason if data.type == "WASTE" else None,
        "reverses_event_id": data.reverses_event_id if data.type == "REVERSAL" else None,
        "batch_id": None, "warnings": [], "clock_skew": clock_skew,
    }
    if clock_skew:
        base["recorded_at"] = now
    ctx = _Ctx(db=db, actor=actor, data=data, item=item, base=base, now=now,
               cache=balance_cache)
    try:
        await _common_checks(ctx)
        events = await _HANDLERS[data.type](ctx)
    except _Rejection as rejection:
        events = [StockEvent(**{**base, **rejection.overrides, "status": "REJECTED",
                                "reject_reason": rejection.code})]
    db.add_all(events)
    await db.flush()
    if balance_cache is not None:
        balance_cache.record(item.id, events)
    await _flag_conflicts(db, actor, item, events, balance_cache)
    return LedgerResult(events)


async def _flag_conflicts(db: AsyncSession, actor: Actor, item: Item,
                          events: list[StockEvent],
                          cache: BalanceCache | None = None) -> None:
    """BE-RULE-07: an accepted late event never rejects later ones. If a batch's running
    balance now dips below zero at or after the event, raise a STOCK_CONFLICT alert."""
    for e in events:
        if e.status != "ACCEPTED" or e.batch_id is None:
            continue
        since, effect = e.occurred_at, signed_quantity(e)
        if e.type == "REVERSAL":
            original = await db.get(StockEvent, e.reverses_event_id)
            since, effect = original.occurred_at, -signed_quantity(original)
        if effect >= 0:
            continue  # adding stock cannot create a shortfall
        if cache is not None:
            lowest = await cache.min_running_from(db, item.id, e.batch_id, since)
        else:
            lowest = await db.scalar(_MIN_BALANCE_FROM, {"batch_id": e.batch_id,
                                                         "since": since})
        if lowest is not None and lowest < 0:
            await raise_stock_conflict(db, actor.facility_id, item, e, int(lowest))


async def raise_stock_conflict(db: AsyncSession, facility_id: uuid.UUID, item: Item,
                               event: StockEvent, lowest: int) -> None:
    batch = await db.get(Batch, event.batch_id)
    when = event.occurred_at.astimezone(LAGOS).strftime("%d %b %Y %H:%M")
    message = (f"{item.name}: batch {batch.batch_number} goes below zero (lowest {lowest} "
               f"{item.base_unit}) after a late {event.type.lower().replace('_', ' ')} logged "
               f"for {when} (Lagos). Check the shelf and log a count adjustment.")
    log.warning("stock conflict: item=%s batch=%s lowest=%d event=%s", item.id, batch.id,
                lowest, event.id)
    # One unread alert per item: a new conflict refreshes it (uq_alert_unread_item).
    stmt = pg_insert(Alert).values(facility_id=facility_id, type="STOCK_CONFLICT",
                                   item_id=item.id, message=message, is_read=False,
                                   created_at=func.clock_timestamp())
    stmt = stmt.on_conflict_do_update(
        index_elements=["facility_id", "type", "item_id"],
        index_where=text("NOT is_read AND item_id IS NOT NULL"),
        set_={"message": message, "updated_at": func.now()})
    await db.execute(stmt)


async def _common_checks(ctx: _Ctx) -> None:
    data, item = ctx.data, ctx.item
    if data.type == "COUNT_ADJUST":
        if data.quantity < 0:
            raise _Rejection("VALIDATION_ERROR")
    elif data.type != "REVERSAL" and data.quantity <= 0:
        raise _Rejection("VALIDATION_ERROR")
    if not item.is_active:
        raise _Rejection("INVALID_REFERENCE")
    if data.department_id is not None:
        await _own_active(ctx.db, Department, data.department_id, item.facility_id,
                          "department_id")
    if data.to_department_id is not None:
        await _own_active(ctx.db, Department, data.to_department_id, item.facility_id,
                          "to_department_id")


async def waste_values(db: AsyncSession, events: list[StockEvent]) -> dict[uuid.UUID, int]:
    """BE-RULE-04: waste value = quantity x the batch's unit cost, per accepted WASTE event."""
    batch_ids = {e.batch_id for e in events
                 if e.type == "WASTE" and e.status == "ACCEPTED" and e.batch_id}
    if not batch_ids:
        return {}
    costs = dict((await db.execute(
        select(Batch.id, Batch.unit_cost_kobo).where(Batch.id.in_(batch_ids)))).all())
    return {e.id: e.quantity * costs[e.batch_id] for e in events
            if e.type == "WASTE" and e.status == "ACCEPTED" and e.batch_id in costs}


async def serialize_events(db: AsyncSession, events: list[StockEvent]) -> list[EventOut]:
    """API shape of stored events, with waste_value_kobo filled in (BE-API-10)."""
    values = await waste_values(db, events)
    return [EventOut.model_validate(e).model_copy(update={"waste_value_kobo": values.get(e.id)})
            for e in events]
