"""BE-IMP-04: turn one file row into the values for a stock event."""
import datetime as dt
import re
import uuid
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

from app.services.imports.mapping import ColumnMapping
from app.services.imports.reader import SPREADSHEET_TYPES, FileRow
from app.services.imports.synonyms import (
    UNIMPORTABLE,
    resolve_category,
    resolve_event_type,
    resolve_waste_reason,
)

LAGOS = ZoneInfo("Africa/Lagos")
_TYPE_ORDER = {"STOCK_IN": 0, "USAGE": 1, "WASTE": 1, "TRANSFER": 1, "COUNT_ADJUST": 2}
_DAY_FIRST = ("%d/%m/%Y", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%d-%m-%Y", "%d.%m.%Y")


class _Invalid(Exception):
    pass


@dataclass
class RowError:
    row: int
    code: str
    message: str
    values: dict[str, Any]


@dataclass
class PreparedRow:
    row: int
    values: dict[str, Any]
    event_type: str
    item_name: str
    quantity: int
    occurred_at: dt.datetime
    category: str | None = None
    base_unit: str | None = None
    batch_number: str | None = None
    expiry_date: dt.date | None = None
    unit_cost_kobo: int | None = None
    department_name: str | None = None
    to_department_name: str | None = None
    supplier_name: str | None = None
    waste_reason: str | None = None
    warnings: list[dict] = field(default_factory=list)


def sort_key(row: PreparedRow):
    """BE-IMP-05: oldest first; at the same moment deliveries, then outflows, then counts."""
    return (row.occurred_at, _TYPE_ORDER.get(row.event_type, 1), row.row)


def json_value(value: Any) -> Any:
    """JSON-safe copy of a cell (spreadsheets and source databases) for reports."""
    if isinstance(value, dt.datetime | dt.date | dt.time):
        return value.isoformat()
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, bytes | bytearray | memoryview):
        return bytes(value).hex()
    if isinstance(value, dt.timedelta):
        return str(value)
    return value


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _text(value: Any) -> str | None:
    if _blank(value):
        return None
    return value.strip() if isinstance(value, str) else str(json_value(value))


def _quantity(value: Any) -> int:
    if isinstance(value, bool):
        raise _Invalid("quantity must be a whole number")
    if isinstance(value, int | float):
        if float(value).is_integer():
            return int(value)
        raise _Invalid(f"quantity must be a whole number, not {value}")
    text = _text(value)
    if text is None:
        raise _Invalid("quantity is empty")
    cleaned = text.replace(",", "").replace(" ", "")
    try:
        number = Decimal(cleaned)
    except InvalidOperation:
        raise _Invalid(f"quantity '{text}' is not a number") from None
    if number != number.to_integral_value():
        raise _Invalid(f"quantity must be a whole number, not {text}")
    return int(number)


def _datetime(value: Any, label: str) -> dt.datetime:
    if isinstance(value, dt.datetime):
        return value if value.tzinfo else value.replace(tzinfo=LAGOS)
    if isinstance(value, dt.date):
        return dt.datetime.combine(value, dt.time.min, tzinfo=LAGOS)
    text = _text(value)
    if text is None:
        raise _Invalid(f"{label} is empty")
    parsed = None
    if re.match(r"^\d{4}-\d{2}-\d{2}", text):
        try:
            parsed = dt.datetime.fromisoformat(text)
        except ValueError:
            parsed = None
    else:
        for fmt in _DAY_FIRST:
            try:
                parsed = dt.datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
    if parsed is None:
        raise _Invalid(f"{label} '{text}' is not a date (use YYYY-MM-DD or DD/MM/YYYY)")
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=LAGOS)


def _date(value: Any, label: str) -> dt.date:
    return _datetime(value, label).date()


def _kobo(value: Any) -> int:
    if isinstance(value, int | float) and not isinstance(value, bool):
        naira = Decimal(str(value))
    else:
        text = _text(value)
        cleaned = re.sub(r"(?i)^(₦|ngn|n)\s*", "", text).replace(",", "").replace(" ", "")
        try:
            naira = Decimal(cleaned)
        except InvalidOperation:
            raise _Invalid(f"unit cost '{text}' is not an amount in naira") from None
    if naira < 0:
        raise _Invalid("unit cost cannot be negative")
    return int((naira * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _pick(values: dict[str, Any], mapping: ColumnMapping, target: str) -> Any:
    if target in mapping.fixed:
        return mapping.fixed[target]
    column = mapping.columns.get(target)
    return values.get(column) if column else None


def prepare_row(file_row: FileRow, columns: list[str], mapping: ColumnMapping,
                file_type: str) -> PreparedRow | RowError:
    """`mapping` must already be validated (fixed values resolved)."""
    values = dict(zip(columns, file_row.values, strict=False))
    original = {c: json_value(v) for c, v in values.items()}
    try:
        return _prepare(file_row.row, values, original, mapping, file_type)
    except _Invalid as exc:
        return RowError(row=file_row.row, code="VALIDATION_ERROR", message=str(exc),
                        values=original)


def _prepare(row_no: int, values: dict[str, Any], original: dict[str, Any],
             mapping: ColumnMapping, file_type: str) -> PreparedRow:
    def pick(target: str) -> Any:
        return _pick(values, mapping, target)

    # Event type (fixed values arrive already canonical).
    raw_type = pick("event_type")
    implied_reason = None
    if "event_type" in mapping.fixed:
        event_type = raw_type
    else:
        text = _text(raw_type)
        resolved = resolve_event_type(text) if text else None
        if resolved is None:
            raise _Invalid(f"unknown event type '{text or ''}'")
        event_type, implied_reason = resolved
    if event_type in UNIMPORTABLE:
        raise _Invalid(UNIMPORTABLE[event_type])

    item_name = _text(pick("item_name"))
    if item_name is None:
        raise _Invalid("item name is empty")

    quantity = _quantity(pick("quantity"))
    if event_type == "COUNT_ADJUST":
        if quantity < 0:  # a count of 0 means an empty shelf, which is fine
            raise _Invalid(f"counted quantity can't be negative (got {quantity})")
    elif quantity <= 0:
        raise _Invalid(f"quantity must be more than 0 (got {quantity})")

    prepared = PreparedRow(row=row_no, values=original, event_type=event_type,
                           item_name=item_name, quantity=quantity,
                           occurred_at=_datetime(pick("occurred_at"), "date"))

    if (category := _text(pick("category"))) is not None:
        prepared.category = resolve_category(category)
        if prepared.category is None:
            raise _Invalid(f"unknown category '{category}'")
    prepared.base_unit = _text(pick("base_unit"))

    if not _blank(expiry := pick("expiry_date")):
        prepared.expiry_date = _date(expiry, "expiry date")
    if not _blank(cost := pick("unit_cost")):
        prepared.unit_cost_kobo = _kobo(cost)

    prepared.department_name = _text(pick("department_name"))
    prepared.to_department_name = _text(pick("to_department_name"))
    prepared.supplier_name = _text(pick("supplier_name"))

    if event_type == "WASTE":
        reason = pick("waste_reason")
        if "waste_reason" in mapping.fixed:
            prepared.waste_reason = reason
        elif (text := _text(reason)) is not None:
            prepared.waste_reason = resolve_waste_reason(text)
            if prepared.waste_reason is None:
                raise _Invalid(f"unknown waste reason '{text}'")
        else:
            prepared.waste_reason = implied_reason  # e.g. "Expired"; else ledger REASON_REQUIRED

    if event_type == "TRANSFER":
        if prepared.department_name is None or prepared.to_department_name is None:
            raise _Invalid("Transfer needs a source and a destination department")
        if prepared.department_name.lower() == prepared.to_department_name.lower():
            raise _Invalid("Transfer source and destination are the same department")

    raw_batch = pick("batch_number")
    # Spreadsheets only: a database column typed as a number is a number on purpose.
    if file_type in SPREADSHEET_TYPES and isinstance(raw_batch, int | float) and not isinstance(
            raw_batch, bool):
        # Kept exactly as the spreadsheet stored it; leading zeros may already be gone.
        prepared.batch_number = str(raw_batch)
        prepared.warnings.append({
            "code": "BATCH_NUMBER_NUMERIC",
            "message": (f"Row {row_no}: batch number was stored as a number in the spreadsheet "
                        f"({raw_batch}); leading zeros may have been lost. Format the column "
                        "as Text to keep them.")})
    else:
        prepared.batch_number = _text(raw_batch)
    if event_type == "STOCK_IN" and prepared.batch_number is None:
        expiry_part = prepared.expiry_date.isoformat() if prepared.expiry_date else "NOEXP"
        cost_part = (str(prepared.unit_cost_kobo) if prepared.unit_cost_kobo is not None
                     else "NOCOST")
        prepared.batch_number = f"IMPORT-{expiry_part}-{cost_part}"
    return prepared
