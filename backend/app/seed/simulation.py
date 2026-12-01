"""Pure-Python simulation of the demo facility's stock (DA-SYN-03..11, BE-SEED-02/04/05).

No database here. For each item, a small discrete-event simulation runs week by week:
- usage drawn from the driven mean,
- a weekly order review with lead times,
- other waste, and the Monday write-off of expired batches.

The output is a plan: the list of events the generator then pushes through the real ledger
(`apply_event`). The model mirrors the ledger rules (FEFO / FIFO pick, expired stock never
issued, batches usable only once received), so every planned event carries the status the
ledger must give it. The generator checks that they agree.

Determinism (BE-SEED-04):
- Every item has its own `random.Random` streams, seeded from (seed, item code): one for
  demand, one for ordering. An item's data never depends on which other items are chosen,
  and calibration knobs never change the demand.
- Event ids are uuid5(seed, item code, counter).
"""
import heapq
import math
import random
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.seed.params import ACUTE, DEPARTMENTS, ItemParam, Params

LAGOS = ZoneInfo("Africa/Lagos")
SEED_NAMESPACE = uuid.UUID("3f6c1a52-8d7e-4b0f-9a61-5e2c7d4b8a10")
_FAR_FUTURE = date(9999, 12, 31)

# ---- facility behaviour (DA-SYN-05/07/09), placeholders until the analyst confirms ----
FORECAST_WEEKS = 4            # the store keeper's "usual usage" = mean of the last 4 weeks
SAFETY_WEEKS = 2.0            # reorder when stock + orders cover less than lead time + 2 weeks
COVER_WEEKS = 4.0             # each order aims to cover ~4 more weeks
OVER_ORDER = (1.2, 1.5)       # DA-SYN-07: over-order by 20-50%
PANIC_FACTOR = 2.0            # DA-SYN-07: Acute Pandemic panic buying, respiratory and ICU
PANIC_GROUPS = frozenset({"respiratory", "icu"})
# Global shortage in Acute: suppliers ration respiratory and ICU items and deliver only
# 30-60% of what was ordered (placeholder assumption; this is what turns the surge into
# the planted stockouts, BE-SEED-05).
ACUTE_FILL_RATE = (0.3, 0.6)
ACUTE_LEAD_FACTOR = 1.5       # DA-SYN-05
LEAD_CLAMP = (3, 30)          # DA-SYN-05
LEAD_JITTER = (0.85, 1.2)
SHELF_AT_RECEIPT = (0.6, 1.0)  # share of the shelf life left when a batch arrives
# Panic-bought stock (Acute, respiratory/ICU) comes from whoever has it, dated to last
# 0.9-1.15x the weeks the whole hoard would take to use at the usage seen when ordering.
# While the surge lasts it is used in time; when usage falls in Recovery the last hoard is
# stranded and expires (BE-SEED-05: the Recovery expiry pile-up).
PANIC_LIFE = (0.9, 1.15)
# A short-dated delivery expires after this share of the weeks it would take to use up,
# so part of it is written off. How often that happens is the calibrated knob.
SHORT_DATED_LIFE = (0.55, 1.0)
OTHER_WASTE_RATE = (0.02, 0.04)  # DA-SYN-09, drawn once per item
WASTE_REASONS = {"DAMAGED": 0.45, "SPOILED": 0.25, "LOST": 0.20, "OVERSTOCK_DISPOSAL": 0.10}
NORMAL_FROM_MEAN = 10.0       # below this weekly mean, usage is Poisson (whole units)

# DA-SYN-08 targets: 7-10% of received drug value expires (aim for the middle), Theatre ~13%.
EXPIRY_TARGET_DRUG = 0.085
EXPIRY_TARGET_THEATRE = 0.13
KNOB_RANGE = (0.0, 1.0)
CALIBRATION_STEPS = 8

SUPPLIERS = {"drug": "Demo Pharma Distributors", "reagent": "Demo Diagnostics Supplies"}
DEFAULT_SUPPLIER = "Demo Medical Supplies"

# Lagos times of day for each kind of event
_OPENING = time(6, 0)
_WRITE_OFF = time(7, 0)
_DELIVERY = time(8, 0)
_REVIEW = time(9, 0)
_USAGE = time(10, 0)
_WASTE = time(16, 0)


def supplier_for(item: ItemParam) -> str:
    return SUPPLIERS.get(item.category, DEFAULT_SUPPLIER)


def event_id(seed: int, item_code: str, n: int) -> uuid.UUID:
    return uuid.uuid5(SEED_NAMESPACE, f"{seed}:{item_code}:{n}")


def lagos_date(moment: datetime) -> date:
    return moment.astimezone(LAGOS).date()


def _at(day: date, clock: time, minutes: int = 0, seconds: int = 0) -> datetime:
    local = datetime.combine(day, clock, tzinfo=LAGOS) + timedelta(minutes=minutes,
                                                                    seconds=seconds)
    return local.astimezone(UTC)


@dataclass(frozen=True)
class Knobs:
    """Share of deliveries that arrive short-dated, found by `calibrate` (DA-SYN-08).
    `general` applies to every item stocked outside Theatre, `theatre` to Theatre's."""
    general: float
    theatre: float


@dataclass(frozen=True)
class PlannedEvent:
    id: uuid.UUID | None  # None only inside calibration runs
    item_code: str
    type: str                      # STOCK_IN, USAGE, WASTE
    quantity: int
    occurred_at: datetime          # UTC
    department: str
    expect: str                    # the status the ledger must give: ACCEPTED or REJECTED
    seq: int                       # order within the item
    batch_number: str | None = None   # STOCK_IN: new batch; WASTE EXPIRED: batch written off
    expiry_date: date | None = None
    unit_cost_kobo: int | None = None
    supplier: str | None = None
    waste_reason: str | None = None
    note: str | None = None


@dataclass(frozen=True)
class OrderRecord:
    item_code: str
    ordered_on: date
    arrives_on: date
    quantity: int
    lead_days: int
    panic: bool
    phase: str
    delivered: int  # less than quantity when suppliers ration (Acute, respiratory/ICU)


@dataclass
class SimResult:
    items: list[ItemParam]
    knobs: Knobs
    events: list[PlannedEvent]
    orders: list[OrderRecord]


@dataclass
class _Batch:
    number: str
    expiry: date | None
    received_at: datetime
    qty: int

    def key(self):
        return (self.expiry or _FAR_FUTURE, self.received_at)


# ---- random draws ----------------------------------------------------------

def _poisson(rng: random.Random, mean: float) -> int:
    limit, k, p = math.exp(-mean), 0, rng.random()
    while p > limit:
        k += 1
        p *= rng.random()
    return k


def draw_count(rng: random.Random, mean: float, cv: float) -> int:
    """DA-SYN-04: a whole number around `mean` with `cv` variation (Poisson for slow movers)."""
    if mean <= 0:
        rng.random()  # keep the stream in step
        return 0
    if mean < NORMAL_FROM_MEAN:
        return _poisson(rng, mean)
    return max(0, round(rng.gauss(mean, cv * mean)))


def order_quantity(*, need: float, pack_size: int, rng: random.Random, panic: bool) -> int:
    """DA-SYN-07: over-order 20-50%, double when panic buying, round up to whole packs."""
    quantity = need * rng.uniform(*OVER_ORDER)
    if panic:
        quantity *= PANIC_FACTOR
    return max(1, math.ceil(quantity / pack_size)) * pack_size


def lead_time_days(item: ItemParam, phase: str, rng: random.Random) -> int:
    """DA-SYN-05: the item's lead time (clamped to 3-30) with some jitter, x1.5 in Acute."""
    low, high = LEAD_CLAMP
    base = min(max(item.lead_time_days, low), high)
    days = min(max(round(base * rng.uniform(*LEAD_JITTER)), low), high)
    if phase == ACUTE:
        days = round(days * ACUTE_LEAD_FACTOR)
    return days


# ---- one item --------------------------------------------------------------

class _ItemSim:
    def __init__(self, item: ItemParam, params: Params, seed: int, start: date, end: date,
                 short_dated: float, with_ids: bool = True):
        self.item, self.params, self.seed = item, params, seed
        self.start, self.end, self.short_dated = start, end, short_dated
        self.cover = COVER_WEEKS
        self.demand_rng = random.Random(f"{seed}:{item.code}:demand")
        self.order_rng = random.Random(f"{seed}:{item.code}:orders")
        self.batches: list[_Batch] = []
        self.pending: dict[int, tuple] = {}     # order -> (qty, delivered, panic, weekly, position)
        self.events: list[PlannedEvent] = []
        self.orders: list[OrderRecord] = []
        self.observed: dict[int, int] = {}      # week index -> attempted usage
        self.order_count = 0
        self.batch_count = 0
        self.ran_out_in_acute = False
        self.heap: list[tuple] = []
        self.heap_seq = 0
        self.end_at = _at(end + timedelta(days=1), time(0, 0))
        self.with_ids = with_ids  # calibration runs skip the uuid work

    # -- helpers --
    def _push(self, at: datetime, kind: str, *payload) -> None:
        if at < self.end_at:
            self.heap_seq += 1
            heapq.heappush(self.heap, (at, self.heap_seq, kind, payload))

    def _emit(self, type_: str, quantity: int, at: datetime, department: str, expect: str = "ACCEPTED",
              **fields) -> None:
        n = len(self.events)
        self.events.append(PlannedEvent(
            id=event_id(self.seed, self.item.code, n) if self.with_ids else None,
                                        item_code=self.item.code, type=type_, quantity=quantity,
                                        occurred_at=at, department=department, expect=expect,
                                        seq=n, **fields))

    def _expected_weekly(self, day: date) -> float:
        index = self.params.drivers.index(self.item.driver_group, day)
        return sum(self.item.usage.values()) * index

    def _usable(self, at: datetime) -> list[_Batch]:
        today = lagos_date(at)
        return sorted((b for b in self.batches
                       if b.qty > 0 and (b.expiry is None or b.expiry >= today)),
                      key=_Batch.key)

    @staticmethod
    def _take(batches: list[_Batch], quantity: int) -> None:
        for b in batches:
            if quantity == 0:
                break
            used = min(b.qty, quantity)
            b.qty -= used
            quantity -= used

    def _receive(self, at: datetime, quantity: int, panic: bool, weekly: float,
                 position: int, note: str | None = None) -> None:
        item, rng = self.item, self.order_rng
        # Always draw the same numbers, so the stream stays in step whatever the knob.
        life = rng.uniform(*SHELF_AT_RECEIPT)
        short, short_life = rng.random(), rng.uniform(*SHORT_DATED_LIFE)
        panic_life = rng.uniform(*PANIC_LIFE)
        expiry = None
        if item.shelf_life_days is not None:
            days = max(1, round(item.shelf_life_days * life))
            if weekly > 0 and panic:
                days = min(days, max(1, round((position + quantity) / weekly * 7
                                              * panic_life)))
            elif weekly > 0 and short < self.short_dated:
                days = min(days, max(1, round(quantity / weekly * 7 * short_life)))
            expiry = lagos_date(at) + timedelta(days=days)
        self.batch_count += 1
        number = f"{item.code}-{lagos_date(at):%Y%m%d}-{self.batch_count:03d}"
        self.batches.append(_Batch(number, expiry, at, quantity))
        self._emit("STOCK_IN", quantity, at, item.home_department, batch_number=number,
                   expiry_date=expiry, unit_cost_kobo=item.unit_cost_kobo,
                   supplier=supplier_for(item), note=note)

    # -- the run --
    def _plan_weeks(self) -> None:
        """Everything that does not depend on stock is drawn up front from the demand
        stream, so calibration (which changes ordering) never changes demand."""
        item, rng = self.item, self.demand_rng
        waste_rate = rng.uniform(*OTHER_WASTE_RATE)
        users = [d for d in DEPARTMENTS if item.usage[d] > 0]
        weights = [item.usage[d] for d in users]
        week, day = 0, self.start
        while day <= self.end:
            self._push(_at(day, _WRITE_OFF), "write_off")
            self._push(_at(day, _REVIEW), "review", week, day)
            index = self.params.drivers.index(item.driver_group, day)
            for position, dept in enumerate(DEPARTMENTS):
                if item.usage[dept] <= 0:
                    continue
                quantity = draw_count(rng, item.usage[dept] * index, item.usage_cv)
                offset, minute = rng.randrange(7), rng.randrange(30)
                if quantity > 0:
                    self._push(_at(day + timedelta(days=offset), _USAGE, 40 * position + minute),
                               "usage", week, dept, quantity)
            expected_waste = waste_rate * sum(weights) * index
            quantity = draw_count(rng, expected_waste, item.usage_cv)
            reason = rng.choices(list(WASTE_REASONS), weights=list(WASTE_REASONS.values()))[0]
            dept = rng.choices(users, weights=weights)[0]
            offset, minute = rng.randrange(7), rng.randrange(60)
            if quantity > 0:
                self._push(_at(day + timedelta(days=offset), _WASTE, minute), "waste", dept,
                           quantity, reason)
            week, day = week + 1, day + timedelta(days=7)

    def run(self) -> None:
        self._plan_weeks()
        # Opening stock on the first morning: enough for lead time + safety + one cover.
        lead = lead_time_days(self.item, self.params.drivers.phase(self.start), self.order_rng)
        weekly = self._expected_weekly(self.start)
        opening = order_quantity(need=weekly * (lead / 7 + SAFETY_WEEKS + self.cover),
                                 pack_size=self.item.pack_size, rng=self.order_rng, panic=False)
        self._receive(_at(self.start, _OPENING), opening, False, weekly, 0)
        while self.heap:
            at, _, kind, payload = heapq.heappop(self.heap)
            getattr(self, f"_on_{kind}")(at, *payload)
            if kind != "review" and kind != "delivery":
                self.batches = [b for b in self.batches if b.qty > 0]  # keep the scan short

    def _on_write_off(self, at: datetime) -> None:
        today = lagos_date(at)
        expired = sorted((b for b in self.batches
                          if b.qty > 0 and b.expiry is not None and b.expiry < today),
                         key=_Batch.key)
        for i, b in enumerate(expired):
            self._emit("WASTE", b.qty, at + timedelta(seconds=i), self.item.home_department,
                       batch_number=b.number, waste_reason="EXPIRED")
            b.qty = 0

    def _on_usage(self, at: datetime, week: int, dept: str, quantity: int) -> None:
        self.observed[week] = self.observed.get(week, 0) + quantity
        usable = self._usable(at)
        available = sum(b.qty for b in usable)
        issued = min(quantity, available)
        if issued:
            self._take(usable, issued)
            self._emit("USAGE", issued, at, dept)
        if quantity > issued:  # BE-RULE-10: the attempt the ledger refuses is the stockout
            if self.params.drivers.phase(lagos_date(at)) == ACUTE:
                self.ran_out_in_acute = True
            self._emit("USAGE", quantity - issued, at + timedelta(minutes=1), dept,
                       expect="REJECTED")

    def _on_waste(self, at: datetime, dept: str, quantity: int, reason: str) -> None:
        stocked = sorted((b for b in self.batches if b.qty > 0), key=_Batch.key)
        quantity = min(quantity, sum(b.qty for b in stocked))
        if quantity:
            self._take(stocked, quantity)
            self._emit("WASTE", quantity, at, dept, waste_reason=reason)

    def _on_review(self, at: datetime, week: int, day: date) -> None:
        # "Usual usage": the last 4 weeks' attempted usage (before the run, the plan).
        expected = self._expected_weekly(day)
        weekly = sum(self.observed.get(w, 0) if w >= 0 else expected
                     for w in range(week - FORECAST_WEEKS, week)) / FORECAST_WEEKS
        phase = self.params.drivers.phase(day)
        lead = lead_time_days(self.item, phase, self.order_rng)
        # DA-SYN-07: panic buying in Acute, once the item has run out (the shock comes
        # first, the panic follows), for respiratory and ICU items: orders are doubled and
        # the store hoards (it reorders at twice the usual level).
        panic = (phase == ACUTE and self.item.driver_group in PANIC_GROUPS
                 and self.ran_out_in_acute)
        hoard = PANIC_FACTOR if panic else 1.0
        # Stock that will have expired before this order could arrive does not count.
        horizon = lagos_date(at) + timedelta(days=lead)
        on_hand = sum(b.qty for b in self._usable(at)
                      if b.expiry is None or b.expiry >= horizon)
        position = on_hand + sum(o[0] for o in self.pending.values())
        reorder_point = weekly * (lead / 7 + SAFETY_WEEKS) * hoard
        if position > reorder_point and position > 0:
            return
        level = weekly * (lead / 7 + SAFETY_WEEKS + self.cover)
        # A panicking store buys a full order whatever it already holds (then doubles it).
        need = level if panic else max(level - position, 1)
        quantity = order_quantity(need=need, pack_size=self.item.pack_size,
                                  rng=self.order_rng, panic=panic)
        self.order_count += 1
        number = self.order_count
        arrives = day + timedelta(days=lead)
        fill = self.order_rng.uniform(*ACUTE_FILL_RATE)  # drawn every time, kept in step
        delivered = quantity
        if phase == ACUTE and self.item.driver_group in PANIC_GROUPS:
            pack = self.item.pack_size
            delivered = max(pack, math.floor(quantity * fill / pack) * pack)
        self.pending[number] = (quantity, delivered, panic, weekly, position)
        self.orders.append(OrderRecord(self.item.code, day, arrives, quantity, lead, panic,
                                       phase, delivered))
        self._push(_at(arrives, _DELIVERY, number % 120), "delivery", number)

    def _on_delivery(self, at: datetime, number: int) -> None:
        order = self.pending.pop(number)
        ordered, delivered, panic, weekly, position = order
        notes = []
        if panic:
            notes.append("Emergency purchase (panic buying)")
        if delivered < ordered:
            notes.append(f"supplier rationed: {delivered} of {ordered} delivered")
        self._receive(at, delivered, panic, weekly, position,
                      "; ".join(notes).capitalize() if notes else None)


# ---- public API ------------------------------------------------------------

def select_items(items: list[ItemParam], limit: int | None) -> list[ItemParam]:
    """`--items N`: take items round-robin across driver groups (file order within a
    group), so a small catalogue still has every story's items."""
    if limit is None or limit >= len(items):
        return list(items)
    groups: dict[str, list[ItemParam]] = {}
    for item in items:
        groups.setdefault(item.driver_group, []).append(item)
    chosen: list[ItemParam] = []
    while len(chosen) < limit:
        for queue in groups.values():
            if queue and len(chosen) < limit:
                chosen.append(queue.pop(0))
    order = {item.code: n for n, item in enumerate(items)}
    return sorted(chosen, key=lambda i: order[i.code])


def _check_range(params: Params, start: date, end: date) -> None:
    if end < start:
        raise ValueError(f"end {end} is before start {start}")
    first, last = params.drivers.first_day, params.drivers.last_day
    if start < first or end > last:
        raise ValueError(f"range {start} to {end} is outside the region drivers "
                         f"({first} to {last}); the drivers file must cover every quarter")


def _run(params: Params, seed: int, start: date, end: date, items: list[ItemParam],
         knobs: Knobs, with_ids: bool = True) -> list[_ItemSim]:
    sims = []
    for item in items:
        knob = knobs.theatre if item.home_department == "Theatre" else knobs.general
        sim = _ItemSim(item, params, seed, start, end, knob, with_ids)
        sim.run()
        sims.append(sim)
    return sims


def simulate(params: Params, *, seed: int, start: date, end: date,
             items: list[ItemParam] | None = None, knobs: Knobs | None = None) -> SimResult:
    items = list(params.items if items is None else items)
    _check_range(params, start, end)
    if knobs is None:
        knobs = calibrate(params, seed=seed, items=items)
    sims = _run(params, seed, start, end, items, knobs)
    position = {item.code: n for n, item in enumerate(items)}
    events = sorted((e for s in sims for e in s.events),
                    key=lambda e: (e.occurred_at, position[e.item_code], e.seq))
    orders = [o for s in sims for o in s.orders]
    return SimResult(items=items, knobs=knobs, events=events, orders=orders)


def _values(events: list[PlannedEvent], items: dict[str, ItemParam]) -> tuple[dict, dict]:
    received: dict[str, int] = {}
    expired: dict[str, int] = {}
    for e in events:
        cost = items[e.item_code].unit_cost_kobo * e.quantity
        if e.type == "STOCK_IN":
            received[e.item_code] = received.get(e.item_code, 0) + cost
        elif e.waste_reason == "EXPIRED":
            expired[e.item_code] = expired.get(e.item_code, 0) + cost
    return received, expired


def _ratio(received: dict, expired: dict, codes) -> float:
    total = sum(received.get(c, 0) for c in codes)
    return sum(expired.get(c, 0) for c in codes) / total if total else 0.0


def rates(result: SimResult) -> tuple[float, float]:
    """(drug expiry rate, Theatre expiry rate) of a plan, by value (DA-SYN-08)."""
    items = {i.code: i for i in result.items}
    received, expired = _values(result.events, items)
    drugs = [c for c, i in items.items() if i.category == "drug"]
    theatre = [c for c, i in items.items() if i.home_department == "Theatre"]
    return _ratio(received, expired, drugs), _ratio(received, expired, theatre)


def _bisect(measure, target: float) -> float:
    """Find the knob where measure(knob) ~ target. Expiry rises with the short-dated
    share."""
    low, high = KNOB_RANGE
    if measure(low) >= target:
        return low
    if measure(high) <= target:
        return high
    for _ in range(CALIBRATION_STEPS):
        mid = (low + high) / 2
        if measure(mid) < target:
            low = mid
        else:
            high = mid
    return round((low + high) / 2, 4)


_CALIBRATION_CACHE: dict[tuple, Knobs] = {}


def calibrate(params: Params, *, seed: int, items: list[ItemParam]) -> Knobs:
    """DA-SYN-08: pick the two short-dated shares so the full timeline expires ~8.5% of
    received drug value and ~13% of Theatre's received value.

    Always run over the whole driver period (not the --from/--to range), so a short range
    uses the same facility behaviour as the full run.
    """
    key = (id(params), seed, tuple(i.code for i in items))
    if key in _CALIBRATION_CACHE:
        return _CALIBRATION_CACHE[key]
    start, end = params.drivers.first_day, params.drivers.last_day
    by_code = {i.code: i for i in items}
    theatre = [i for i in items if i.home_department == "Theatre"]
    other_drugs = [i for i in items if i.home_department != "Theatre" and i.category == "drug"]

    def run(subset, knobs):
        events = [e for s in _run(params, seed, start, end, subset, knobs, False)
                  for e in s.events]
        return _values(events, by_code)

    def theatre_rate(knob: float) -> float:
        received, expired = run(theatre, Knobs(0.0, knob))
        return _ratio(received, expired, [i.code for i in theatre])

    theatre_knob = _bisect(theatre_rate, EXPIRY_TARGET_THEATRE) if theatre else 0.0
    fixed_received, fixed_expired = run([i for i in theatre if i.category == "drug"],
                                        Knobs(0.0, theatre_knob))

    def drug_rate(knob: float) -> float:
        received, expired = run(other_drugs, Knobs(knob, theatre_knob))
        received.update(fixed_received)
        expired.update(fixed_expired)
        return _ratio(received, expired, list(received))

    general_knob = _bisect(drug_rate, EXPIRY_TARGET_DRUG) if other_drugs else 0.0
    knobs = Knobs(general=general_knob, theatre=theatre_knob)
    _CALIBRATION_CACHE[key] = knobs
    return knobs
