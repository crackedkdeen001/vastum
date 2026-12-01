"""BE-SEED-01..05: build the demo facility and its 2018-2024 ledger.

1. Simulate (app.seed.simulation): a deterministic plan of events from the DA-SYN files.
2. Create the facility, departments, suppliers, users and items, all with deterministic ids.
3. Push every planned event through `apply_event` (BE-SEED-03), the same rules every other
   path uses. A shared `BalanceCache`, `known_new=True` and `lock=False` keep it fast, as in
   file import. Seeded events are stored with source IMPORT and client_device_id
   "seed-<seed>".
4. Commit once: a failed run leaves nothing behind.

The plan says which status each event must get; any disagreement with the ledger is reported
as a mismatch (the tests require none).

`reset_demo` removes only the demo facility's rows (see its docstring for the trigger).
"""
import math
import time
import uuid
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from functools import lru_cache

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.catalogue import Department, Item, Supplier
from app.models.facility import Facility
from app.models.user import User
from app.schemas.events import EventIn
from app.seed.params import DEPARTMENTS, ItemParam, Params, load_params
from app.seed.simulation import (
    DEFAULT_SUPPLIER,
    LEAD_CLAMP,
    SAFETY_WEEKS,
    SEED_NAMESPACE,
    SUPPLIERS,
    Knobs,
    PlannedEvent,
    select_items,
    simulate,
)
from app.services.ledger import Actor, BalanceCache, apply_event

DEMO_FACILITY_NAME = "Demo General Hospital, Lagos"
DEMO_SYSTEM_CODE = "NGA-R01"  # BE-DM-01: the official dataset region the drivers come from
DEMO_STATE, DEMO_LGA = "Lagos", "Ikeja"


@dataclass(frozen=True)
class DemoUser:
    role: str
    full_name: str
    email: str
    password: str  # documented demo password; meets the BE-AUTH-01 policy


DEMO_USERS = (
    DemoUser("admin", "Demo Admin", "admin@demo-hospital.example", "DemoAdmin#2024"),
    DemoUser("logger", "Demo Logger", "logger@demo-hospital.example", "DemoLogger#2024"),
    DemoUser("viewer", "Demo Viewer", "viewer@demo-hospital.example", "DemoViewer#2024"),
)

# Tables holding facility rows, deleted children first (foreign keys).
_FACILITY_TABLES = ("recommendation", "forecast", "ai_job", "invitation", "alert", "sync_run",
                    "db_connection", "import_job", "batch", "item", "department", "supplier",
                    "app_user")


# Transient indexes that make the reset's foreign-key checks cheap (see reset_demo).
_RESET_INDEXES = (("tmp_seed_reset_reverses", "reverses_event_id"),
                  ("tmp_seed_reset_batch", "batch_id"))


class SeedError(Exception):
    """The seed cannot run as asked (e.g. the demo facility already exists)."""


@dataclass
class SeedReport:
    facility_id: uuid.UUID
    seed: int
    start: date
    end: date
    items: int
    knobs: Knobs
    planned: int = 0
    applied: int = 0
    accepted_by_type: dict[str, int] = field(default_factory=dict)
    rejected_by_reason: dict[str, int] = field(default_factory=dict)
    mismatches: list[str] = field(default_factory=list)
    simulate_seconds: float = 0.0
    apply_seconds: float = 0.0


@lru_cache
def default_params() -> Params:
    """The parameter files in app/seed/params, read once per process."""
    return load_params()


def _uid(seed: int, *parts: str) -> uuid.UUID:
    return uuid.uuid5(SEED_NAMESPACE, ":".join((str(seed), *parts)))


async def demo_facility(db: AsyncSession) -> Facility | None:
    return await db.scalar(select(Facility).where(Facility.name == DEMO_FACILITY_NAME,
                                                  Facility.system_code == DEMO_SYSTEM_CODE)
                           .limit(1))


async def reset_demo(db: AsyncSession) -> int:
    """Delete the demo facility and everything it owns, and nothing else. Returns the number
    of stock events removed (0 when there is no demo facility).

    Stock events are immutable: trigger `trg_stock_event_immutable` blocks UPDATE and DELETE.
    The delete runs in ONE transaction that disables that trigger, deletes only this
    facility's events, and enables it again before the commit. ALTER TABLE is
    transactional in PostgreSQL, so if anything fails the rollback restores the trigger
    too. It needs the app's database role to own stock_event (it does: migrations create
    it). The ALTER briefly locks stock_event, so run it when nobody is logging.

    Speed: the foreign keys reverses_event_id (self-reference) and batch_id only have partial
    indexes, so without help PostgreSQL checks every deleted event and batch with a full scan
    of stock_event (minutes for the 7-year demo). Two plain indexes are created inside the
    same transaction and dropped before the commit, so no schema change outlives the reset.
    """
    facility = await demo_facility(db)
    if facility is None:
        return 0
    params = {"f": facility.id}
    try:
        for name, column in _RESET_INDEXES:
            await db.execute(text(f"CREATE INDEX {name} ON stock_event ({column})"))
        await db.execute(text("ALTER TABLE stock_event DISABLE TRIGGER trg_stock_event_immutable"))
        deleted = (await db.execute(text("DELETE FROM stock_event WHERE facility_id = :f"),
                                    params)).rowcount
        await db.execute(text("ALTER TABLE stock_event ENABLE TRIGGER trg_stock_event_immutable"))
        for table in _FACILITY_TABLES:
            await db.execute(text(f"DELETE FROM {table} WHERE facility_id = :f"), params)
        await db.execute(text("DELETE FROM facility WHERE id = :f"), params)
        for name, _ in _RESET_INDEXES:
            await db.execute(text(f"DROP INDEX {name}"))
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    db.expunge_all()  # the ORM must not hand back the deleted rows
    return deleted


def _reorder_level(item: ItemParam) -> int:
    lead = min(max(item.lead_time_days, LEAD_CLAMP[0]), LEAD_CLAMP[1])
    return math.ceil(sum(item.usage.values()) * (lead / 7 + SAFETY_WEEKS))


async def _check_free(db: AsyncSession) -> None:
    if await demo_facility(db) is not None:
        raise SeedError(f'The demo facility "{DEMO_FACILITY_NAME}" already exists. '
                        "Run again with --reset to replace it.")
    taken = (await db.scalars(select(User.email).where(
        func.lower(User.email).in_([u.email for u in DEMO_USERS])))).all()
    if taken:
        raise SeedError(f"{', '.join(taken)} already belongs to another facility; the demo "
                        "users need these emails.")


async def _create_rows(db: AsyncSession, seed: int, items: list[ItemParam]) -> dict:
    facility = Facility(id=_uid(seed, "facility"), name=DEMO_FACILITY_NAME,
                        system_code=DEMO_SYSTEM_CODE, state=DEMO_STATE, lga=DEMO_LGA,
                        timezone="Africa/Lagos", currency="NGN")
    db.add(facility)
    await db.flush()
    departments = {name: Department(id=_uid(seed, "department", name), facility_id=facility.id,
                                    name=name) for name in DEPARTMENTS}
    suppliers = {name: Supplier(id=_uid(seed, "supplier", name), facility_id=facility.id,
                                name=name)
                 for name in (*SUPPLIERS.values(), DEFAULT_SUPPLIER)}
    users = {u.role: User(id=_uid(seed, "user", u.role), facility_id=facility.id,
                          full_name=u.full_name, email=u.email,
                          password_hash=hash_password(u.password), role=u.role)
             for u in DEMO_USERS}
    catalogue = {i.code: Item(
        id=_uid(seed, "item", i.code), facility_id=facility.id, name=i.name,
        category=i.category, base_unit=i.base_unit, pack_size=i.pack_size,
        reorder_level=_reorder_level(i),
        lead_time_days=min(max(i.lead_time_days, LEAD_CLAMP[0]), LEAD_CLAMP[1]),
        shelf_life_days=i.shelf_life_days, waste_weight_grams=i.waste_weight_grams)
        for i in items}
    db.add_all([*departments.values(), *suppliers.values(), *users.values(),
                *catalogue.values()])
    await db.flush()
    return {"facility": facility, "departments": departments, "suppliers": suppliers,
            "users": users, "items": catalogue}


def _event_in(e: PlannedEvent, rows: dict, batch_ids: dict, seed: int) -> EventIn:
    batch_id = None
    if e.type == "WASTE" and e.waste_reason == "EXPIRED":
        batch_id = batch_ids[(e.item_code, e.batch_number)]  # write off that exact batch
    stock_in = e.type == "STOCK_IN"
    return EventIn(
        id=e.id, type=e.type, item_id=rows["items"][e.item_code].id, quantity=e.quantity,
        occurred_at=e.occurred_at, department_id=rows["departments"][e.department].id,
        batch_id=batch_id, waste_reason=e.waste_reason, note=e.note,
        client_device_id=f"seed-{seed}",
        batch_number=e.batch_number if stock_in else None,
        expiry_date=e.expiry_date if stock_in else None,
        unit_cost_kobo=e.unit_cost_kobo if stock_in else None,
        supplier_id=rows["suppliers"][e.supplier].id if stock_in else None)


async def generate(db: AsyncSession, *, seed: int, start: date, end: date,
                   items_limit: int | None = None, params: Params | None = None,
                   knobs: Knobs | None = None, now: datetime | None = None,
                   progress: Callable[[int, int], None] | None = None) -> SeedReport:
    """Create the demo facility and its ledger, then commit. `knobs=None` calibrates them
    (DA-SYN-08); tests pass fixed knobs to stay fast."""
    params = params or default_params()
    now = now or datetime.now(UTC)
    await _check_free(db)
    items = select_items(params.items, items_limit)

    began = time.perf_counter()
    plan = simulate(params, seed=seed, start=start, end=end, items=items, knobs=knobs)
    simulated = time.perf_counter()

    rows = await _create_rows(db, seed, items)
    report = SeedReport(facility_id=rows["facility"].id, seed=seed, start=start, end=end,
                        items=len(items), knobs=plan.knobs, planned=len(plan.events),
                        simulate_seconds=simulated - began)
    users = rows["users"]
    admin = Actor(user_id=users["admin"].id, facility_id=rows["facility"].id, role="admin")
    logger = Actor(user_id=users["logger"].id, facility_id=rows["facility"].id, role="logger")
    cache = BalanceCache()
    batch_ids: dict[tuple[str, str], uuid.UUID] = {}
    accepted: Counter = Counter()
    rejected: Counter = Counter()
    for n, planned in enumerate(plan.events, start=1):
        actor = admin if planned.type == "STOCK_IN" else logger  # store vs ward staff
        result = await apply_event(db, actor, _event_in(planned, rows, batch_ids, seed),
                                   source="IMPORT", now=now, lock=False,
                                   balance_cache=cache, known_new=True)
        first = result.events[0]
        if first.status == "ACCEPTED":
            accepted[planned.type] += 1
            if planned.type == "STOCK_IN":
                batch_ids[(planned.item_code, planned.batch_number)] = first.batch_id
        else:
            rejected[first.reject_reason] += 1
        if first.status != planned.expect and len(report.mismatches) < 20:
            report.mismatches.append(
                f"{planned.item_code} {planned.type} x{planned.quantity} at "
                f"{planned.occurred_at:%Y-%m-%d %H:%M}Z: planned {planned.expect}, ledger "
                f"{first.status} {first.reject_reason or ''}".rstrip())
        report.applied += 1
        if progress and n % 5_000 == 0:
            progress(n, len(plan.events))
    await db.commit()
    report.accepted_by_type = dict(sorted(accepted.items()))
    report.rejected_by_reason = dict(sorted(rejected.items()))
    report.apply_seconds = time.perf_counter() - simulated
    return report
