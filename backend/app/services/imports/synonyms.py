"""Common wording in exports mapped to Vastum's values (case-insensitive)."""
import re

from app.models.catalogue import ITEM_CATEGORIES

# value -> (event type, implied waste reason)
_EVENT_TYPES: dict[str, tuple[str, str | None]] = {}
for words, meaning in (
    (("stock in", "stockin", "stock_in", "in", "received", "receipt", "receive", "purchase",
      "purchased", "delivery", "delivered", "restock", "grn"), ("STOCK_IN", None)),
    (("usage", "use", "used", "issue", "issued", "dispensed", "dispense", "consumed",
      "consumption", "out", "stock out", "stockout"), ("USAGE", None)),
    (("waste", "wasted", "wastage", "disposed", "disposal", "written off", "write off"),
     ("WASTE", None)),
    (("expired", "expiry"), ("WASTE", "EXPIRED")),
    (("damaged",), ("WASTE", "DAMAGED")),
    (("count", "count adjust", "count_adjust", "stock count", "stocktake", "stock take",
      "adjustment", "physical count"), ("COUNT_ADJUST", None)),
    (("transfer", "transferred", "moved", "move"), ("TRANSFER", None)),
    (("reversal", "reverse", "correction", "void"), ("REVERSAL", None)),
):
    for word in words:
        _EVENT_TYPES[word] = meaning

_WASTE_REASONS = {
    "expired": "EXPIRED", "expiry": "EXPIRED",
    "damaged": "DAMAGED", "damage": "DAMAGED", "broken": "DAMAGED",
    "spoiled": "SPOILED", "spoilt": "SPOILED", "spoilage": "SPOILED",
    "lost": "LOST", "missing": "LOST", "stolen": "LOST",
    "overstock": "OVERSTOCK_DISPOSAL", "overstock disposal": "OVERSTOCK_DISPOSAL",
    "overstock_disposal": "OVERSTOCK_DISPOSAL",
}

UNIMPORTABLE = {
    "REVERSAL": "Reversals can't be imported: there's no reference to the original event",
}


def _key(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def resolve_event_type(value: str) -> tuple[str, str | None] | None:
    return _EVENT_TYPES.get(_key(value))


def resolve_waste_reason(value: str) -> str | None:
    return _WASTE_REASONS.get(_key(value))


def resolve_category(value: str) -> str | None:
    key = _key(value)
    return key if key in ITEM_CATEGORIES else None
