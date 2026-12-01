"""BE-AI-02…05 recommendation rules: pure functions returning the evidence numbers.

Every figure a recommendation shows is computed here (PRD: "AI never invents numbers").
Quantities are whole units; money is integer kobo. `weekly_forecast` is the mean of the
8 forecast weeks rounded to 2 decimals, the same number vw_weekly_use_projection exposes.
"""
import math
import statistics
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

Z_SERVICE_LEVEL = 1.65           # BE-AI-02, about 95% cycle service level
SAFETY_WEEKS = 26                # decision 3: spread of the last 26 complete weeks
MIN_HISTORY_WEEKS = 4            # decision 3: no reorder/overstock for newer items
COVER_WEEKS_AFTER_LEAD = 4       # BE-AI-02: order lead time + 4 weeks
EXPIRY_MIN_KOBO = 1_000_000      # BE-AI-03: ₦10,000
OVERSTOCK_WEEKS, KEEP_WEEKS = 12, 8  # BE-AI-04
ANOMALY_MIN_KOBO = 500_000       # BE-AI-05: ₦5,000
ANOMALY_Z = 2
ANOMALY_WEEKS = 8


@dataclass(frozen=True)
class BatchStock:
    batch_id: uuid.UUID
    batch_number: str
    expiry_date: date | None
    received_at: datetime
    on_hand: int
    unit_cost_kobo: int


@dataclass
class Finding:
    evidence: dict
    saving_kobo: int | None


def _ceil(x: float | Decimal) -> int:
    # Rounded first so float noise (5.000000001) does not add a unit.
    return math.ceil(round(float(x), 6))


def _sd(values: list[int]) -> float:
    return statistics.stdev(values) if len(values) >= 2 else 0.0


def weekly_use(forecast_values: list[float]) -> Decimal:
    mean = sum(Decimal(str(v)) for v in forecast_values) / len(forecast_values)
    return mean.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _cover(on_hand: int, f: Decimal) -> float | None:
    return round(on_hand / float(f), 1) if f > 0 else None


def _fefo_key(b: BatchStock):
    return (b.expiry_date or date.max, b.received_at, str(b.batch_id))


def in_date(batches: list[BatchStock], as_of: date) -> list[BatchStock]:
    return [b for b in batches if b.on_hand > 0 and (b.expiry_date is None
                                                     or b.expiry_date >= as_of)]


# ---- BE-AI-02 --------------------------------------------------------------------------

def reorder(*, weekly_forecast: Decimal, recent_usage: list[int], history_weeks: int,
            on_hand: int, lead_time_days: int, pack_size: int | None) -> Finding | None:
    if history_weeks < MIN_HISTORY_WEEKS:
        return None
    f, lead_weeks = float(weekly_forecast), lead_time_days / 7
    safety = _ceil(Z_SERVICE_LEVEL * _sd(recent_usage[-SAFETY_WEEKS:]) * math.sqrt(lead_weeks))
    reorder_point = _ceil(f * lead_weeks + safety)
    if on_hand > reorder_point:
        return None
    qty = _ceil(f * (lead_weeks + COVER_WEEKS_AFTER_LEAD) + safety - on_hand)
    if pack_size and pack_size > 1:
        qty = math.ceil(qty / pack_size) * pack_size
    if qty <= 0:
        return None
    return Finding({"on_hand": on_hand, "weekly_forecast": f, "lead_time_days": lead_time_days,
                    "safety_stock": safety, "reorder_point": reorder_point, "order_qty": qty,
                    "pack_size": pack_size, "weeks_of_cover": _cover(on_hand, weekly_forecast)},
                   None)


# ---- BE-AI-03 --------------------------------------------------------------------------

def allocate_fefo(batches: list[BatchStock], weekly_forecast: Decimal, as_of: date
                  ) -> list[dict]:
    """Per batch with stock and an expiry date, in FEFO order: projected use before expiry
    and what is left at risk. Same arithmetic as vw_expiry_risk (BE-VIEW-06): demand up to
    a batch's expiry D = ⌊f × max(days, 0) ÷ 7⌋, used batch by batch, earliest first."""
    rows, used = [], 0
    for b in sorted((b for b in batches if b.on_hand > 0 and b.expiry_date), key=_fefo_key):
        days = (b.expiry_date - as_of).days
        demand = int((weekly_forecast * max(days, 0) / 7).to_integral_value(rounding="ROUND_FLOOR"))
        cumulative = min(used + b.on_hand, max(demand, used))
        projected = cumulative - used
        used = cumulative
        at_risk = b.on_hand - projected
        rows.append({"batch_id": str(b.batch_id), "batch_number": b.batch_number,
                     "expiry_date": b.expiry_date.isoformat(), "on_hand": b.on_hand,
                     "projected_use": projected, "at_risk_qty": at_risk,
                     "at_risk_value_kobo": at_risk * b.unit_cost_kobo,
                     "expired": b.expiry_date < as_of})
    return rows


def expiry_risk(batches: list[BatchStock], weekly_forecast: Decimal, as_of: date
                ) -> Finding | None:
    rows = allocate_fefo(batches, weekly_forecast, as_of)
    value = sum(r["at_risk_value_kobo"] for r in rows)
    if value < EXPIRY_MIN_KOBO:
        return None
    at_risk = [{k: v for k, v in r.items() if k != "batch_id"}
               for r in rows if r["at_risk_qty"] > 0]
    return Finding({"at_risk_qty": sum(r["at_risk_qty"] for r in rows),
                    "at_risk_value_kobo": value, "weekly_forecast": float(weekly_forecast),
                    "batches": at_risk}, value)


# ---- BE-AI-04 --------------------------------------------------------------------------

def overstock(batches: list[BatchStock], weekly_forecast: Decimal, *, history_weeks: int,
              as_of: date) -> Finding | None:
    if history_weeks < MIN_HISTORY_WEEKS:
        return None
    usable = sorted(in_date(batches, as_of), key=_fefo_key)
    on_hand = sum(b.on_hand for b in usable)
    if on_hand <= 0 or on_hand <= OVERSTOCK_WEEKS * weekly_forecast:
        return None
    keep = min(_ceil(KEEP_WEEKS * weekly_forecast), on_hand)
    excess, value, left = on_hand - keep, 0, on_hand - keep
    for b in reversed(usable):  # the excess is what would be used last
        take = min(b.on_hand, left)
        value, left = value + take * b.unit_cost_kobo, left - take
        if not left:
            break
    return Finding({"on_hand": on_hand, "weekly_forecast": float(weekly_forecast),
                    "weeks_of_cover": _cover(on_hand, weekly_forecast), "keep_qty": keep,
                    "excess_qty": excess, "excess_value_kobo": value}, value)


# ---- BE-AI-05 --------------------------------------------------------------------------

def waste_anomaly(this_week_kobo: int, previous_kobo: list[int], *, week_start: date
                  ) -> Finding | None:
    if this_week_kobo < ANOMALY_MIN_KOBO:
        return None
    mean = sum(previous_kobo) / len(previous_kobo)
    sd = _sd(previous_kobo)
    if sd == 0:
        z = None  # decision 5: flat history, any rise above it counts
        if this_week_kobo <= mean:
            return None
    else:
        z = (this_week_kobo - mean) / sd
        if z < ANOMALY_Z:
            return None
    saving = round(this_week_kobo - mean)
    return Finding({"week_start": week_start.isoformat(), "waste_value_kobo": this_week_kobo,
                    "previous_mean_kobo": round(mean), "previous_sd_kobo": round(sd),
                    "z_score": None if z is None else round(z, 2),
                    "weeks_compared": len(previous_kobo)}, saving)
