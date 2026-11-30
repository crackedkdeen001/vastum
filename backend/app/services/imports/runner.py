"""BE-IMP-03/05/06: match names, then push every row through the ledger.

Used twice: by preview as a dry run inside a savepoint that is rolled back (exact totals,
nothing kept, no item locks), and by commit for real, committing every CHUNK rows.
"""
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.catalogue import Department, Item, Supplier
from app.models.event import StockEvent
from app.schemas.events import EventIn
from app.services.imports.mapping import ColumnMapping
from app.services.imports.reader import ParsedFile
from app.services.imports.rows import LAGOS, PreparedRow, RowError, prepare_row, sort_key
from app.services.ledger import Actor, BalanceCache, apply_event

CHUNK = 500
# Fixed namespace so the same (facility, file, row) always yields the same event id.
IMPORT_NAMESPACE = uuid.UUID("6d1f8c1e-3b0a-4f5e-9c2d-7a8b9e0f1a2b")

_REJECT_MESSAGES = {
    "INSUFFICIENT_STOCK": "Not enough {item} in stock on {date} for this {kind}",
    "EXPIRY_REQUIRED": "Drugs need an expiry date when stock comes in",
    "REASON_REQUIRED": "Waste needs a reason",
    "INVALID_REFERENCE": "The item, department or supplier is inactive",
    "VALIDATION_ERROR": ("Check the quantity, batch number and unit cost "
                         "(a new batch needs a unit cost)"),
}
_WARNING_MESSAGES = {
    "EXPIRED_ON_ARRIVAL": "Row {row}: this batch had already expired when it was received",
}


@dataclass
class RowOutcome:
    row: int
    status: str                       # VALID, INVALID, DUPLICATE
    values: dict[str, Any]
    code: str | None = None
    message: str | None = None
    warnings: list[dict] = field(default_factory=list)


@dataclass
class RunResult:
    outcomes: list[RowOutcome]
    will_create: dict[str, list[str]]

    def count(self, status: str) -> int:
        return sum(o.status == status for o in self.outcomes)

    @property
    def warned(self) -> int:
        return sum(bool(o.warnings) and o.status == "VALID" for o in self.outcomes)


def event_id(facility_id: uuid.UUID, file_hash: str, row: int) -> uuid.UUID:
    """BE-IMP-06: deterministic per (facility, file, row), so a re-upload is a no-op."""
    return uuid.uuid5(IMPORT_NAMESPACE, f"{facility_id}:{file_hash}:{row}")


class _Names:
    """Case-insensitive name -> row, for one facility (BE-IMP-03)."""

    def __init__(self, model, rows):
        self.model = model
        self.by_key = {r.name.lower(): r for r in rows}
        self.missing: dict[str, tuple[str, PreparedRow]] = {}

    def want(self, name: str | None, source: PreparedRow) -> None:
        if name and name.lower() not in self.by_key:
            self.missing.setdefault(name.lower(), (name, source))

    def id_of(self, name: str | None) -> uuid.UUID | None:
        return self.by_key[name.lower()].id if name else None


async def _names(db: AsyncSession, model, facility_id: uuid.UUID) -> _Names:
    rows = await db.scalars(select(model).where(model.facility_id == facility_id))
    return _Names(model, list(rows))


def _reject_message(code: str, p: PreparedRow) -> str:
    template = _REJECT_MESSAGES.get(code, code)
    return template.format(item=p.item_name, kind=p.event_type.lower().replace("_", " "),
                           date=p.occurred_at.astimezone(LAGOS).strftime("%d %b %Y"))


async def run_import(db: AsyncSession, *, actor: Actor, file_name: str, file_hash: str,
                     parsed: ParsedFile, mapping: ColumnMapping, dry_run: bool,
                     event_id_for: Callable[[PreparedRow], uuid.UUID] | None = None,
                     note_for: Callable[[PreparedRow], str] | None = None,
                     source: str = "IMPORT") -> RunResult:
    """Shared by file import (BE-IMP-05) and the database link (BE-IMP-09/11), which passes
    its own row ids (connection + primary key), notes and source = DB_SYNC."""
    if event_id_for is None:
        def event_id_for(p: PreparedRow) -> uuid.UUID:
            return event_id(actor.facility_id, file_hash, p.row)
    if note_for is None:
        def note_for(p: PreparedRow) -> str:
            return f"Imported from {file_name}, row {p.row}"
    outcomes: dict[int, RowOutcome] = {}
    prepared: list[PreparedRow] = []
    for file_row in parsed.rows:
        result = prepare_row(file_row, parsed.columns, mapping, parsed.file_type)
        if isinstance(result, RowError):
            outcomes[result.row] = RowOutcome(row=result.row, status="INVALID",
                                              values=result.values, code=result.code,
                                              message=result.message)
        else:
            prepared.append(result)

    items = await _names(db, Item, actor.facility_id)
    departments = await _names(db, Department, actor.facility_id)
    suppliers = await _names(db, Supplier, actor.facility_id)
    for p in prepared:
        items.want(p.item_name, p)
        departments.want(p.department_name, p)
        departments.want(p.to_department_name, p)
        suppliers.want(p.supplier_name, p)
    will_create = {key: sorted(name for name, _ in names.missing.values())
                   for key, names in (("items", items), ("departments", departments),
                                      ("suppliers", suppliers))}

    # Created in both modes; a dry run's savepoint rollback removes them again.
    for name, first_row in items.missing.values():
        items.by_key[name.lower()] = Item(
            facility_id=actor.facility_id, name=name, category=first_row.category or "other",
            base_unit=first_row.base_unit or "unit")
    for names in (departments, suppliers):
        for name, _ in names.missing.values():
            names.by_key[name.lower()] = names.model(facility_id=actor.facility_id, name=name)
    db.add_all([*items.by_key.values(), *departments.by_key.values(),
                *suppliers.by_key.values()])
    await db.flush()

    # BE-IMP-06: find rows already imported with one query instead of one per row.
    ids = {p.row: event_id_for(p) for p in prepared}
    existing: set[uuid.UUID] = set()
    id_list = list(ids.values())
    for start in range(0, len(id_list), 5_000):
        existing.update(await db.scalars(select(StockEvent.id).where(
            StockEvent.id.in_(id_list[start:start + 5_000]))))

    cache = BalanceCache()  # one item history load per run instead of per row
    for done, p in enumerate(sorted(prepared, key=sort_key), start=1):
        if ids[p.row] in existing:
            outcomes[p.row] = RowOutcome(row=p.row, status="DUPLICATE", values=p.values,
                                         message="Already imported")
            continue
        outcomes[p.row] = await _apply(db, actor, p, items, departments, suppliers,
                                       ids[p.row], note_for(p), source, dry_run, cache)
        if not dry_run and done % CHUNK == 0:
            await db.commit()

    return RunResult(outcomes=[outcomes[r] for r in sorted(outcomes)], will_create=will_create)


async def _apply(db, actor, p: PreparedRow, items, departments, suppliers,
                 row_event_id: uuid.UUID, note: str, source: str, dry_run: bool,
                 cache: BalanceCache) -> RowOutcome:
    outcome = RowOutcome(row=p.row, status="VALID", values=p.values, warnings=list(p.warnings))
    try:
        data = EventIn(
            id=row_event_id, type=p.event_type,
            item_id=items.id_of(p.item_name), quantity=p.quantity, occurred_at=p.occurred_at,
            batch_number=p.batch_number, expiry_date=p.expiry_date,
            unit_cost_kobo=p.unit_cost_kobo, waste_reason=p.waste_reason,
            department_id=departments.id_of(p.department_name),
            to_department_id=departments.id_of(p.to_department_name),
            supplier_id=suppliers.id_of(p.supplier_name) if p.event_type == "STOCK_IN" else None,
            note=note[:1000])
    except ValidationError:
        outcome.status, outcome.code = "INVALID", "VALIDATION_ERROR"
        outcome.message = _reject_message("VALIDATION_ERROR", p)
        return outcome
    try:
        result = await apply_event(db, actor, data, source=source, lock=not dry_run,
                                   balance_cache=cache, known_new=True)
    except AppError as exc:
        outcome.status, outcome.code, outcome.message = "INVALID", exc.code, exc.message
        return outcome

    if result.replayed:
        outcome.status, outcome.message = "DUPLICATE", "Already imported"
        return outcome
    first = result.events[0]
    if first.status == "REJECTED":
        outcome.status, outcome.code = "INVALID", first.reject_reason
        outcome.message = _reject_message(first.reject_reason, p)
        if first.reject_reason == "INSUFFICIENT_STOCK" and p.event_type == "USAGE":
            outcome.message = await _expired_stock_message(db, cache, data, p) or outcome.message
        return outcome
    for code in first.warnings:
        outcome.warnings.append({"code": code, "message": _WARNING_MESSAGES.get(
            code, code).format(row=p.row)})
    return outcome



async def _expired_stock_message(db, cache: BalanceCache, data: EventIn,
                                 p: PreparedRow) -> str | None:
    """USAGE never takes expired batches (BE-RULE-03). If expired stock is what is left,
    say so instead of a plain "not enough stock"."""
    today = p.occurred_at.astimezone(LAGOS).date()
    balances = await cache.balances(db, data.item_id, data.occurred_at)
    expired = sum(b.on_hand for b in balances
                  if b.on_hand > 0 and b.expiry_date is not None and b.expiry_date < today)
    if expired <= 0:
        return None
    usable = sum(b.on_hand for b in balances if b.on_hand > 0) - expired
    day = today.strftime("%d %b %Y")
    return (f"Not enough in-date {p.item_name} on {day}: {usable} usable, {expired} expired. "
            "Expired stock can't be issued; log it as WASTE with reason EXPIRED.")


def report_entries(result: RunResult) -> tuple[list[dict], list[dict]]:
    """(errors, warnings) for the import report (BE-DM-08)."""
    errors = [{"row": o.row, "code": o.code, "message": o.message, "values": o.values}
              for o in result.outcomes if o.status == "INVALID"]
    warnings = [{"row": o.row, **w, "values": o.values}
                for o in result.outcomes if o.status == "VALID" for w in o.warnings]
    return errors, warnings

