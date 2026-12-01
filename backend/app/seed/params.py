"""DA-SYN parameter files read by the seed generator (BE-SEED-02).

Two CSV files in one folder (default: app/seed/params/, see the README there):
- item_parameters.csv: one row per catalogue item (DA-SYN-01, 02, 04, 05, 06, 11).
- region_drivers.csv: one row per quarter, 2018 Q1-2024 Q4 (DA-SYN-03), with the
  official pandemic phase of that quarter.

The analyst's real files replace the placeholders with no code change, as long as they keep
the same columns. Every problem raises ParamError naming the file, row and column.
"""
import csv
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parent / "params"
ITEMS_FILE = "item_parameters.csv"
DRIVERS_FILE = "region_drivers.csv"

DEPARTMENTS = ("Emergency", "Pharmacy", "Theatre", "Maternity", "Male Ward")
CENTRAL_STORE = "Pharmacy"
CATEGORIES = ("drug", "consumable", "reagent", "equipment", "other")
DRIVER_GROUPS = ("respiratory", "icu", "general_ward", "theatre", "chronic")
PHASES = ("Pre-Pandemic", "Acute Pandemic", "Recovery", "Post-Pandemic")
ACUTE = "Acute Pandemic"

# DA-SYN-06 shelf life per category, in days (None = no upper bound / no rule).
SHELF_LIFE_RANGE = {"drug": (180, 730), "consumable": (1095, None), "reagent": (90, 365)}
USAGE_CV_RANGE = (0.15, 0.30)  # DA-SYN-04


def usage_column(department: str) -> str:
    return "usage_" + department.lower().replace(" ", "_")


ITEM_COLUMNS = ("item_code", "name", "category", "base_unit", "pack_size", "unit_cost_ngn",
                "shelf_life_days", "lead_time_days", "waste_weight_grams", "driver_group",
                *(usage_column(d) for d in DEPARTMENTS), "usage_cv")
DRIVER_COLUMNS = ("year_quarter", "pandemic_phase", *DRIVER_GROUPS)


class ParamError(ValueError):
    """A parameter file is missing, malformed or breaks a DA-SYN rule."""


@dataclass(frozen=True)
class ItemParam:
    code: str
    name: str
    category: str
    base_unit: str
    pack_size: int
    unit_cost_kobo: int
    shelf_life_days: int | None
    lead_time_days: int
    waste_weight_grams: float
    driver_group: str
    usage: dict[str, float] = field(hash=False)  # base weekly usage per department
    usage_cv: float

    @property
    def home_department(self) -> str:
        """Where the item is stocked: the one department that uses it, otherwise the
        central store (Pharmacy). Stock-ins and expiry write-offs are logged there."""
        users = [d for d in DEPARTMENTS if self.usage[d] > 0]
        return users[0] if len(users) == 1 else CENTRAL_STORE


@dataclass(frozen=True)
class QuarterDriver:
    year: int
    quarter: int
    phase: str
    index: dict[str, float]  # driver group -> index (2019 mean = 1.0)


@dataclass
class Drivers:
    quarters: dict[tuple[int, int], QuarterDriver]

    @property
    def first_quarter(self) -> tuple[int, int]:
        return min(self.quarters)

    @property
    def last_quarter(self) -> tuple[int, int]:
        return max(self.quarters)

    @property
    def first_day(self) -> date:
        y, q = self.first_quarter
        return date(y, 3 * q - 2, 1)

    @property
    def last_day(self) -> date:
        y, q = self.last_quarter
        return date(y, 12, 31) if q == 4 else date(y, 3 * q + 1, 1) - timedelta(days=1)

    def _quarter(self, day: date) -> QuarterDriver:
        """The day's quarter. After the file's last quarter (the official data ends in
        2024 Q4) its values and phase carry forward, so the demo ledger can run to today."""
        key = (day.year, (day.month - 1) // 3 + 1)
        if key > self.last_quarter:
            return self.quarters[self.last_quarter]
        try:
            return self.quarters[key]
        except KeyError:
            raise ParamError(f"region drivers have no row for {key[0]} Q{key[1]}") from None

    def index(self, group: str, day: date) -> float:
        return self._quarter(day).index[group]

    def phase(self, day: date) -> str:
        return self._quarter(day).phase


@dataclass
class Params:
    items: list[ItemParam]
    drivers: Drivers


# ---- loading ---------------------------------------------------------------

def _read(path: Path, required: tuple[str, ...]) -> list[dict[str, str]]:
    if not path.is_file():
        raise ParamError(f"{path.name}: file not found in {path.parent}")
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        missing = [c for c in required if c not in header]
        if missing:
            raise ParamError(f"{path.name} is missing columns: {', '.join(missing)}")
        reader.fieldnames = header
        rows = [{k: (v or "").strip() for k, v in row.items() if k} for row in reader]
    if not rows:
        raise ParamError(f"{path.name} has no data rows")
    return rows


class _Row:
    """Typed access to one CSV row, with errors naming file, row and column."""

    def __init__(self, path: Path, number: int, values: dict[str, str]):
        self.path, self.row_number, self.values = path, number, values

    def error(self, column: str, problem: str) -> ParamError:
        return ParamError(f"{self.path.name} row {self.row_number}, column {column}: {problem}")

    def text(self, column: str) -> str:
        value = self.values.get(column, "")
        if not value:
            raise self.error(column, "a value is required")
        return value

    def choice(self, column: str, allowed: tuple[str, ...]) -> str:
        value = self.text(column)
        if value not in allowed:
            raise self.error(column, f"{value!r} is not one of {', '.join(allowed)}")
        return value

    def number(self, column: str, *, optional: bool = False, minimum: float = 0,
               strictly_positive: bool = False) -> Decimal | None:
        raw = self.values.get(column, "")
        if raw == "":
            if optional:
                return None
            raise self.error(column, "a value is required")
        try:
            value = Decimal(raw.replace(",", ""))
        except InvalidOperation:
            raise self.error(column, f"{raw!r} is not a number") from None
        if not value.is_finite() or value < minimum or (strictly_positive and value <= 0):
            raise self.error(column, f"{raw!r} must be {'above' if strictly_positive else 'at least'}"
                                     f" {minimum}")
        return value

    def integer(self, column: str, **kwargs) -> int | None:
        value = self.number(column, **kwargs)
        if value is None:
            return None
        if value != value.to_integral_value():
            raise self.error(column, f"{value} must be a whole number")
        return int(value)


def load_items(path: Path) -> list[ItemParam]:
    path = Path(path)
    items: list[ItemParam] = []
    seen: set[str] = set()
    for number, values in enumerate(_read(path, ITEM_COLUMNS), start=2):
        row = _Row(path, number, values)
        code = row.text("item_code")
        if code in seen:
            raise row.error("item_code", f"duplicate item code {code!r}")
        seen.add(code)
        category = row.choice("category", CATEGORIES)
        shelf = row.integer("shelf_life_days", optional=True, strictly_positive=True)
        low, high = SHELF_LIFE_RANGE.get(category, (None, None))
        if category == "drug" and shelf is None:
            raise row.error("shelf_life_days", "drugs need a shelf life (expiry is required)")
        if shelf is not None and ((low is not None and shelf < low)
                                  or (high is not None and shelf > high)):
            limit = f"{low}-{high}" if high else f"{low}+"
            raise row.error("shelf_life_days",
                            f"{shelf} is outside the DA-SYN-06 range for {category} ({limit})")
        usage = {d: float(row.number(usage_column(d))) for d in DEPARTMENTS}
        if not any(usage.values()):
            raise row.error("usage_*", "every usage column is 0; at least one department "
                                       "must use the item")
        cv = float(row.number("usage_cv"))
        if not USAGE_CV_RANGE[0] <= cv <= USAGE_CV_RANGE[1]:
            raise row.error("usage_cv", f"{cv} is outside the DA-SYN-04 range 0.15-0.30")
        cost = row.number("unit_cost_ngn", strictly_positive=True)
        items.append(ItemParam(
            code=code, name=row.text("name"), category=category,
            base_unit=row.text("base_unit"),
            pack_size=row.integer("pack_size", strictly_positive=True),
            unit_cost_kobo=int((cost * 100).to_integral_value()),
            shelf_life_days=shelf,
            lead_time_days=row.integer("lead_time_days", strictly_positive=True),
            waste_weight_grams=float(row.number("waste_weight_grams")),
            driver_group=row.choice("driver_group", DRIVER_GROUPS),
            usage=usage, usage_cv=cv))
    return items


_QUARTER = re.compile(r"^(\d{4}) Q([1-4])$")


def load_drivers(path: Path) -> Drivers:
    path = Path(path)
    raw: dict[tuple[int, int], tuple[str, dict[str, float]]] = {}
    for number, values in enumerate(_read(path, DRIVER_COLUMNS), start=2):
        row = _Row(path, number, values)
        label = row.text("year_quarter")
        match = _QUARTER.match(label)
        if not match:
            raise row.error("year_quarter", f"{label!r} is not in the form '2020 Q2'")
        key = (int(match[1]), int(match[2]))
        if key in raw:
            raise row.error("year_quarter", f"duplicate quarter {label}")
        phase = row.choice("pandemic_phase", PHASES)
        index = {g: float(row.number(g, strictly_positive=True)) for g in DRIVER_GROUPS}
        raw[key] = (phase, index)

    first, last = min(raw), max(raw)
    y, q = first
    while (y, q) <= last:
        if (y, q) not in raw:
            raise ParamError(f"{path.name}: missing quarter {y} Q{q} (quarters must be "
                             "continuous)")
        y, q = (y + 1, 1) if q == 4 else (y, q + 1)

    base_quarters = [(2019, q) for q in (1, 2, 3, 4)]
    if any(k not in raw for k in base_quarters):
        raise ParamError(f"{path.name}: all four 2019 quarters are needed to index the "
                         "drivers to their 2019 average (DA-SYN-03)")
    # DA-SYN-03: each driver indexed to its 2019 average = 1.0 (a no-op for indexed files).
    base = {g: sum(raw[k][1][g] for k in base_quarters) / 4 for g in DRIVER_GROUPS}
    quarters = {
        key: QuarterDriver(key[0], key[1], phase, {g: v[g] / base[g] for g in DRIVER_GROUPS})
        for key, (phase, v) in raw.items()
    }
    return Drivers(quarters)


def load_params(directory: Path | str = DEFAULT_DIR) -> Params:
    directory = Path(directory)
    return Params(items=load_items(directory / ITEMS_FILE),
                  drivers=load_drivers(directory / DRIVERS_FILE))
