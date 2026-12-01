"""BE-API-20…23: analytics read from the vw_* views only, so the API and the analyst's
dashboard always show the same numbers (BE-AC-05, DA-DSH-06). Periods are inclusive
Africa/Lagos dates; every query is filtered by facility.
"""
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

NEAR_EXPIRY_DAYS = 30  # DA-MET-06
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class WasteGroup(StrEnum):
    item = "item"
    category = "category"
    department = "department"
    reason = "reason"
    month = "month"


class Interval(StrEnum):
    week = "week"
    month = "month"


@dataclass(frozen=True)
class Period:
    start: date
    end: date

    def params(self, facility_id: uuid.UUID) -> dict:
        return {"f": facility_id, "start": self.start, "end": self.end}


_IN_PERIOD = "facility_id = :f AND lagos_date BETWEEN :start AND :end"


async def summary(db: AsyncSession, facility_id: uuid.UUID, period: Period) -> dict:
    params = period.params(facility_id)
    spend, usage = (await db.execute(text(f"""
        SELECT COALESCE(SUM(value_kobo) FILTER (WHERE type = 'STOCK_IN'), 0),
               COALESCE(SUM(value_kobo) FILTER (WHERE type = 'USAGE'), 0)
        FROM vw_event_valued
        WHERE {_IN_PERIOD} AND type IN ('STOCK_IN', 'USAGE')"""), params)).one()
    waste, expiry_loss = (await db.execute(text(f"""
        SELECT COALESCE(SUM(value_kobo), 0),
               COALESCE(SUM(value_kobo) FILTER (WHERE waste_reason = 'EXPIRED'), 0)
        FROM vw_waste_detail WHERE {_IN_PERIOD}"""), params)).one()
    stockouts = await db.scalar(text(f"SELECT COUNT(*) FROM vw_stockouts WHERE {_IN_PERIOD}"),
                                params)
    near_expiry = await db.scalar(text(
        "SELECT COUNT(DISTINCT item_id) FROM vw_stock_on_hand "
        "WHERE facility_id = :f AND on_hand > 0 AND days_to_expiry <= :days"),
        {"f": facility_id, "days": NEAR_EXPIRY_DAYS})
    below = await db.scalar(text(
        "SELECT COUNT(*) FROM vw_item_stock WHERE facility_id = :f AND below_reorder"),
        {"f": facility_id})
    consumed = int(usage) + int(waste)
    return {
        "from": period.start, "to": period.end,
        "total_spend_kobo": int(spend),                                  # DA-MET-01
        "waste_value_kobo": int(waste),                                  # DA-MET-02 (M1)
        "usage_value_kobo": int(usage),
        "waste_rate": int(waste) / consumed if consumed else 0.0,        # DA-MET-03 (M2)
        "expiry_loss_kobo": int(expiry_loss),                            # DA-MET-04 (M3)
        "stockout_events": int(stockouts),                               # DA-MET-05 (M4)
        "items_near_expiry": int(near_expiry),                           # DA-MET-06
        "items_below_reorder": int(below),                               # DA-MET-07
    }


_WASTE_KEYS = {
    WasteGroup.item: ("item_id::text", "item_name"),
    WasteGroup.category: ("category", "category"),
    WasteGroup.department: ("department_id::text", "department_name"),
    WasteGroup.reason: ("waste_reason", "waste_reason"),
    WasteGroup.month: ("to_char(lagos_date, 'YYYY-MM')", "to_char(lagos_date, 'YYYY-MM')"),
}


def _label(group: WasteGroup, raw: str | None) -> str:
    if raw is None:
        return "No department"
    if group in (WasteGroup.category, WasteGroup.reason):
        return raw.replace("_", " ").capitalize()
    if group is WasteGroup.month:
        year, month = raw.split("-")
        return f"{_MONTHS[int(month) - 1]} {year}"
    return raw


async def waste_breakdown(db: AsyncSession, facility_id: uuid.UUID, period: Period,
                          group: WasteGroup) -> list[dict]:
    key, label = _WASTE_KEYS[group]
    rows = (await db.execute(text(f"""
        SELECT {key} AS key, MIN({label}) AS label,
               SUM(quantity)::bigint AS quantity, SUM(value_kobo)::bigint AS value_kobo
        FROM vw_waste_detail WHERE {_IN_PERIOD}
        GROUP BY {key}"""), period.params(facility_id))).all()
    data = [{"key": r.key, "label": _label(group, r.label), "quantity": int(r.quantity),
             "value_kobo": int(r.value_kobo)} for r in rows]
    if group is WasteGroup.month:
        return sorted(data, key=lambda r: r["key"])
    return sorted(data, key=lambda r: (-r["value_kobo"], r["label"]))


def _bucket(day: date, interval: Interval) -> date:
    if interval is Interval.week:
        return day - timedelta(days=day.weekday())
    return day.replace(day=1)


def _next_bucket(start: date, interval: Interval) -> date | None:
    """The following bucket, or None past the last date Python can represent."""
    try:
        if interval is Interval.week:
            return start + timedelta(weeks=1)
        return (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    except OverflowError:
        return None


def bucket_count(period: Period, interval: Interval) -> int:
    first = _bucket(period.start, interval)
    if interval is Interval.week:
        return (period.end - first).days // 7 + 1
    return (period.end.year - first.year) * 12 + period.end.month - first.month + 1


async def trend(db: AsyncSession, facility_id: uuid.UUID, period: Period,
                interval: Interval) -> list[dict]:
    """Spend and waste per week (Monday start) or month, one row per period even if empty.
    Only events inside [from, to] count, so the first and last buckets may be partial."""
    rows = (await db.execute(text(f"""
        SELECT date_trunc(:unit, lagos_date::timestamp)::date AS period,
               COALESCE(SUM(value_kobo) FILTER (WHERE type = 'STOCK_IN'), 0) AS spend,
               COALESCE(SUM(value_kobo) FILTER (WHERE type = 'WASTE'), 0) AS waste
        FROM vw_event_valued
        WHERE {_IN_PERIOD} AND type IN ('STOCK_IN', 'WASTE')
        GROUP BY 1"""), {**period.params(facility_id), "unit": interval.value})).all()
    found = {r.period: (int(r.spend), int(r.waste)) for r in rows}
    data, bucket = [], _bucket(period.start, interval)
    while bucket is not None and bucket <= period.end:
        spend, waste = found.get(bucket, (0, 0))
        data.append({"period": bucket, "spend_kobo": spend, "waste_value_kobo": waste})
        bucket = _next_bucket(bucket, interval)
    return data


async def expiry_risk(db: AsyncSession, facility_id: uuid.UUID, days: int) -> list[dict]:
    """BE-API-23: batches expiring within `days` (expired-on-shelf included, BE-RULE-09)."""
    rows = await db.execute(text("""
        SELECT batch_id, batch_number, item_id, item_name, category, expiry_date,
               days_to_expiry, is_expired, on_hand, unit_cost_kobo,
               projected_use_before_expiry, at_risk_qty, at_risk_value_kobo
        FROM vw_expiry_risk
        WHERE facility_id = :f AND days_to_expiry <= :days
        ORDER BY expiry_date, received_at, batch_id"""), {"f": facility_id, "days": days})
    return [dict(r._mapping) for r in rows]
