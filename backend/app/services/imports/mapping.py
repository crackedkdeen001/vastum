"""BE-IMP-02: which file column (or fixed value) feeds each target field.

Shared with the direct database link (Phase 8, BE-IMP-08), which maps table columns the
same way.
"""
import re

from pydantic import BaseModel, Field

from app.core.errors import AppError
from app.services.imports.synonyms import (
    UNIMPORTABLE,
    resolve_category,
    resolve_event_type,
    resolve_waste_reason,
)

TARGETS = ("item_name", "category", "base_unit", "event_type", "quantity", "batch_number",
           "expiry_date", "unit_cost", "department_name", "to_department_name",
           "supplier_name", "waste_reason", "occurred_at")
REQUIRED = ("item_name", "quantity", "occurred_at", "event_type")
FIXABLE = ("event_type", "category", "base_unit", "department_name", "to_department_name",
           "supplier_name", "waste_reason")

# Normalised header names (lowercase letters and digits only) suggested for each target.
_SUGGEST = {
    "occurred_at": ("date", "txndate", "transactiondate", "datetime", "occurredat", "time",
                    "eventdate", "entrydate"),
    "item_name": ("item", "itemname", "drug", "drugname", "product", "productname",
                  "commodity", "description", "name"),
    "event_type": ("type", "eventtype", "transactiontype", "txntype", "movement",
                   "movementtype", "action"),
    "quantity": ("qty", "quantity", "units", "amount"),
    "batch_number": ("batch", "batchno", "batchnumber", "lot", "lotno", "lotnumber"),
    "expiry_date": ("expiry", "expirydate", "exp", "expdate", "expires", "expiration"),
    "unit_cost": ("unitcost", "unitprice", "price", "cost", "costperunit", "priceperunit"),
    "department_name": ("department", "dept", "ward", "from", "fromdepartment", "location"),
    "to_department_name": ("to", "todepartment", "destination", "issuedto", "towards"),
    "supplier_name": ("supplier", "vendor", "suppliername"),
    "waste_reason": ("reason", "wastereason"),
    "category": ("category", "class"),
    "base_unit": ("unit", "uom", "baseunit", "unitofmeasure"),
}


class ColumnMapping(BaseModel):
    columns: dict[str, str] = Field(default_factory=dict)
    fixed: dict[str, str] = Field(default_factory=dict)


def _normalise(name: str) -> str:
    # Drop bracketed currency or unit hints like "(₦)" before comparing.
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\(.*?\)", "", name.lower()))


# Second pass: keywords contained in a header ("Drug/Item Description", "Ward/Unit").
# Specific fields go first, so "Expiry Date" is taken as expiry before "date" can claim it
# as the event date, "Unit Price" as cost before "unit", and "Item Class" as category before
# "item" can claim it as the item name.
_CONTAINS = (
    ("expiry_date", ("expir",)),
    ("unit_cost", ("price", "cost")),
    ("base_unit", ("unitofmeasure", "uom")),
    ("to_department_name", ("issuedto", "destination", "todept", "toward")),
    ("waste_reason", ("reason", "writeoff")),
    ("category", ("class", "category")),
    ("department_name", ("ward", "department", "dept", "location")),
    ("batch_number", ("batch", "lot")),
    ("supplier_name", ("supplier", "vendor")),
    ("quantity", ("qty", "quantity")),
    ("occurred_at", ("date",)),                 # "Movement Date" is a date, not a type
    ("event_type", ("type", "movement")),
    ("item_name", ("item", "drug", "product", "description", "commodity")),
)


def suggest_mapping(columns: list[str]) -> dict[str, str]:
    """Best guess at the mapping from the header names (FE-IMP-02 auto-suggest)."""
    suggestion: dict[str, str] = {}
    used: set[str] = set()

    def take(target: str, matches) -> None:
        for column in columns:
            if column not in used and matches(_normalise(column)):
                suggestion[target] = column
                used.add(column)
                return

    for target, names in _SUGGEST.items():      # exact header names first
        take(target, lambda name, names=names: name in names)
    for target, keywords in _CONTAINS:          # then headers containing a keyword
        if target not in suggestion:
            take(target, lambda name, kw=keywords: any(k in name for k in kw))
    return {t: suggestion[t] for t in _SUGGEST if t in suggestion}


def validate_mapping(mapping: ColumnMapping, columns: list[str]) -> ColumnMapping:
    """Checks the mapping against the file's columns and resolves fixed values to their
    canonical form. Raises IMPORT_MAPPING_INVALID listing every problem."""
    problems: list[dict] = []

    def problem(target: str, message: str) -> None:
        problems.append({"target": target, "message": message})

    for target, column in mapping.columns.items():
        if target not in TARGETS:
            problem(target, f"'{target}' is an unknown field")
        elif column not in columns:
            problem(target, f"column '{column}' is not in the file")

    fixed: dict[str, str] = {}
    for target, value in mapping.fixed.items():
        if target not in TARGETS:
            problem(target, f"'{target}' is an unknown field")
            continue
        if target not in FIXABLE:
            problem(target, f"'{target}' cannot be a fixed value")
            continue
        if target in mapping.columns:
            problem(target, f"'{target}' is mapped to both a column and a fixed value")
            continue
        value = value.strip()
        if not value:
            problem(target, "fixed value is empty")
            continue
        if target == "event_type":
            resolved = resolve_event_type(value)
            if resolved is None:
                problem(target, f"unknown event type '{value}'")
                continue
            if resolved[0] in UNIMPORTABLE:
                problem(target, UNIMPORTABLE[resolved[0]])
                continue
            value = resolved[0]
            if resolved[1] and "waste_reason" not in mapping.columns:
                fixed.setdefault("waste_reason", resolved[1])
        elif target == "category" and (value := resolve_category(value)) is None:
            problem(target, f"unknown category '{mapping.fixed[target]}'")
            continue
        elif target == "waste_reason" and (value := resolve_waste_reason(value)) is None:
            problem(target, f"unknown waste reason '{mapping.fixed[target]}'")
            continue
        fixed[target] = value

    for target in REQUIRED:
        if target not in mapping.columns and target not in fixed:
            problem(target, f"'{target}' must be mapped to a column"
                    + (" or given a fixed value" if target in FIXABLE else ""))

    if problems:
        raise AppError("IMPORT_MAPPING_INVALID", "The column mapping has problems",
                       status=422, details={"problems": problems})
    return ColumnMapping(columns=dict(mapping.columns), fixed=fixed)
