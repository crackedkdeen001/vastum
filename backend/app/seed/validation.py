"""Checks on a stored ledger: does the seeded data do what DA-SYN and BE-SEED-05 promise?

Everything reads the database (accepted events net of reversals, through the
`ledger_effective_event` view), so the checks see exactly what the analyst and the dashboard
will see. Used by the CLI summary and the tests.
"""
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.seed.params import ACUTE, Params
from app.seed.simulation import EXPIRY_TARGET_THEATRE

EXPIRY_BAND_DRUG = (0.07, 0.10)        # DA-SYN-08 / DA-SRC-04
TOLERANCE = 0.02                        # the notebook's +/-2 percentage points
PRE, RECOVERY = "Pre-Pandemic", "Recovery"
DAYS_PER_QUARTER = 365.25 / 4


@dataclass(frozen=True)
class ExpiryRates:
    drug: float      # expired value / received value, drug items, whole facility
    theatre: float   # expired value / received value, everything stocked into Theatre


@dataclass
class Check:
    name: str
    passed: bool
    detail: str
    numbers: dict[str, float] = field(default_factory=dict)


# ---- headline numbers ------------------------------------------------------

_EXPIRY = text("""
    SELECT
      SUM(CASE WHEN e.type = 'STOCK_IN' AND i.category = 'drug'
               THEN e.quantity * b.unit_cost_kobo ELSE 0 END) AS drug_in,
      SUM(CASE WHEN e.waste_reason = 'EXPIRED' AND i.category = 'drug'
               THEN e.quantity * b.unit_cost_kobo ELSE 0 END) AS drug_expired,
      SUM(CASE WHEN e.type = 'STOCK_IN' AND d.name = 'Theatre'
               THEN e.quantity * b.unit_cost_kobo ELSE 0 END) AS theatre_in,
      SUM(CASE WHEN e.waste_reason = 'EXPIRED' AND d.name = 'Theatre'
               THEN e.quantity * b.unit_cost_kobo ELSE 0 END) AS theatre_expired
    FROM ledger_effective_event e
    JOIN batch b ON b.id = e.batch_id
    JOIN item i ON i.id = e.item_id
    LEFT JOIN department d ON d.id = e.department_id
    WHERE e.facility_id = :f
""")


def _share(part, whole) -> float:
    return float(part or 0) / float(whole) if whole else 0.0


async def expiry_rates(db: AsyncSession, facility_id: uuid.UUID) -> ExpiryRates:
    """DA-SYN-08 by value. Theatre counts what was stocked into, and written off from, the
    Theatre department."""
    row = (await db.execute(_EXPIRY, {"f": facility_id})).one()
    return ExpiryRates(drug=_share(row.drug_expired, row.drug_in),
                       theatre=_share(row.theatre_expired, row.theatre_in))


def expiry_target_checks(rates: ExpiryRates) -> list[Check]:
    """DA-SYN validation: reproduce DA-SYN-08 within +/-2 percentage points."""
    low, high = EXPIRY_BAND_DRUG[0] - TOLERANCE, EXPIRY_BAND_DRUG[1] + TOLERANCE
    t_low, t_high = EXPIRY_TARGET_THEATRE - TOLERANCE, EXPIRY_TARGET_THEATRE + TOLERANCE
    return [
        Check("expiry_drug", low <= rates.drug <= high,
              f"drug expiry {rates.drug:.1%} (target 7-10%, accepted {low:.0%}-{high:.0%})",
              {"rate": rates.drug}),
        Check("expiry_theatre", t_low <= rates.theatre <= t_high,
              f"Theatre expiry {rates.theatre:.1%} (target ~13%, accepted "
              f"{t_low:.0%}-{t_high:.0%})", {"rate": rates.theatre}),
    ]


async def other_waste_rate(db: AsyncSession, facility_id: uuid.UUID) -> float:
    """DA-SYN-09: damaged, spoiled, lost and overstock disposal as a share of usage (units)."""
    row = (await db.execute(text("""
        SELECT SUM(CASE WHEN type = 'WASTE' AND waste_reason <> 'EXPIRED' THEN quantity END),
               SUM(CASE WHEN type = 'USAGE' THEN quantity END)
        FROM ledger_effective_event WHERE facility_id = :f"""), {"f": facility_id})).one()
    return _share(row[0], row[1])


async def stockout_days(db: AsyncSession, facility_id: uuid.UUID) -> list[tuple[uuid.UUID, date]]:
    """BE-RULE-10: a USAGE rejected for INSUFFICIENT_STOCK, or the item's on-hand reaching 0,
    is one stockout per item per (Lagos) day."""
    rows = await db.execute(text("""
        WITH running AS (
            SELECT item_id, occurred_at, signed_qty,
                   SUM(signed_qty) OVER (PARTITION BY item_id
                                         ORDER BY occurred_at, sync_seq) AS on_hand
            FROM ledger_effective_event
            WHERE facility_id = :f AND batch_id IS NOT NULL
        )
        SELECT item_id, (occurred_at AT TIME ZONE 'Africa/Lagos')::date FROM running
        WHERE signed_qty < 0 AND on_hand = 0
        UNION
        SELECT item_id, (occurred_at AT TIME ZONE 'Africa/Lagos')::date FROM stock_event
        WHERE facility_id = :f AND type = 'USAGE' AND status = 'REJECTED'
          AND reject_reason = 'INSUFFICIENT_STOCK'
    """), {"f": facility_id})
    return [(item_id, day) for item_id, day in rows]


async def negative_batches(db: AsyncSession, facility_id: uuid.UUID) -> int:
    """Batches whose running balance (in occurred_at order) ever drops below zero."""
    return int(await db.scalar(text("""
        SELECT COUNT(*) FROM (
            SELECT batch_id, MIN(running) AS lowest FROM (
                SELECT batch_id, SUM(signed_qty) OVER (PARTITION BY batch_id
                                                       ORDER BY occurred_at, sync_seq) AS running
                FROM ledger_effective_event
                WHERE facility_id = :f AND batch_id IS NOT NULL
            ) s GROUP BY batch_id
        ) t WHERE lowest < 0"""), {"f": facility_id}) or 0)


async def ledger_counts(db: AsyncSession,
                        facility_id: uuid.UUID) -> tuple[dict[str, int], dict[str, int]]:
    """(accepted events by type, rejected events by reason)."""
    rows = (await db.execute(text("""
        SELECT status, CASE WHEN status = 'ACCEPTED' THEN type ELSE reject_reason END, COUNT(*)
        FROM stock_event WHERE facility_id = :f GROUP BY 1, 2 ORDER BY 1, 2"""),
        {"f": facility_id})).all()
    accepted = {key: n for status, key, n in rows if status == "ACCEPTED"}
    rejected = {key: n for status, key, n in rows if status == "REJECTED"}
    return accepted, rejected


# ---- planted stories (BE-SEED-05 / DA-SYN-10) ------------------------------

async def _phase_days(db: AsyncSession, facility_id: uuid.UUID, params: Params) -> dict[str, int]:
    """How many days of each pandemic phase the stored ledger covers."""
    first, last = (await db.execute(text("""
        SELECT MIN((occurred_at AT TIME ZONE 'Africa/Lagos')::date),
               MAX((occurred_at AT TIME ZONE 'Africa/Lagos')::date)
        FROM stock_event WHERE facility_id = :f"""), {"f": facility_id})).one()
    days: dict[str, int] = defaultdict(int)
    day = first
    while first is not None and day <= last:
        days[params.drivers.phase(day)] += 1
        day += timedelta(days=1)
    return days


def _per(value: float, days: int, period: float) -> float:
    return value / days * period if days else 0.0


async def _groups(db: AsyncSession, facility_id: uuid.UUID,
                  params: Params) -> dict[uuid.UUID, str]:
    by_name = {i.name: i.driver_group for i in params.items}
    rows = await db.execute(text("SELECT id, name FROM item WHERE facility_id = :f"),
                            {"f": facility_id})
    return {item_id: by_name.get(name, "") for item_id, name in rows}


async def _stockout_story(db, facility_id, params, days, groups) -> Check:
    counts: dict[str, int] = defaultdict(int)
    for item_id, day in await stockout_days(db, facility_id):
        if groups.get(item_id) == "respiratory":
            counts[params.drivers.phase(day)] += 1
    acute = _per(counts[ACUTE], days[ACUTE], 7)
    pre = _per(counts[PRE], days[PRE], 7)
    passed = counts[ACUTE] >= 10 and acute >= 2 * pre
    return Check("acute_respiratory_stockouts", passed,
                 f"respiratory stockout days: {acute:.2f}/week in Acute Pandemic "
                 f"({counts[ACUTE]} days) vs {pre:.2f}/week Pre-Pandemic",
                 {"acute_days": counts[ACUTE], "acute_per_week": acute, "pre_per_week": pre})


async def _expiry_story(db, facility_id, params, days, groups) -> Check:
    rows = await db.execute(text("""
        SELECT e.item_id, (e.occurred_at AT TIME ZONE 'Africa/Lagos')::date,
               e.quantity * b.unit_cost_kobo,
               EXISTS (SELECT 1 FROM stock_event s
                       WHERE s.batch_id = e.batch_id AND s.type = 'STOCK_IN'
                         AND s.note LIKE 'Emergency purchase%')
        FROM ledger_effective_event e JOIN batch b ON b.id = e.batch_id
        WHERE e.facility_id = :f AND e.type = 'WASTE' AND e.waste_reason = 'EXPIRED'
    """), {"f": facility_id})
    value: dict[str, int] = defaultdict(int)
    panic_value = 0
    for item_id, day, kobo, panic in rows:
        if groups.get(item_id) in ("respiratory", "icu"):
            phase = params.drivers.phase(day)
            value[phase] += kobo
            if panic and phase == RECOVERY:
                panic_value += kobo
    per_q = {p: _per(value[p], days[p], DAYS_PER_QUARTER) / 100 for p in (PRE, ACUTE, RECOVERY)}
    passed = (per_q[RECOVERY] >= 1.4 * per_q[PRE] and per_q[RECOVERY] > per_q[ACUTE]
              and panic_value > 0)
    return Check("recovery_expiry_pile_up", passed,
                 f"respiratory/ICU expiry: NGN {per_q[RECOVERY]:,.0f}/quarter in Recovery "
                 f"(NGN {panic_value / 100:,.0f} from panic-bought batches) vs "
                 f"NGN {per_q[ACUTE]:,.0f} Acute and NGN {per_q[PRE]:,.0f} Pre-Pandemic",
                 {"recovery_per_quarter": per_q[RECOVERY], "acute_per_quarter": per_q[ACUTE],
                  "pre_per_quarter": per_q[PRE], "recovery_panic_value": panic_value / 100})


async def _theatre_story(db, facility_id, params, days, groups) -> Check:
    rows = await db.execute(text("""
        SELECT item_id, (occurred_at AT TIME ZONE 'Africa/Lagos')::date, quantity
        FROM ledger_effective_event WHERE facility_id = :f AND type = 'USAGE'
    """), {"f": facility_id})
    used: dict[str, int] = defaultdict(int)
    for item_id, day, quantity in rows:
        if groups.get(item_id) == "theatre":
            used[params.drivers.phase(day)] += quantity
    weekly = {p: _per(used[p], days[p], 7) for p in (PRE, ACUTE, RECOVERY)}
    passed = weekly[RECOVERY] >= 1.2 * weekly[PRE] and weekly[ACUTE] < weekly[PRE]
    return Check("theatre_surge", passed,
                 f"theatre item usage: {weekly[RECOVERY]:,.0f}/week in Recovery vs "
                 f"{weekly[PRE]:,.0f} Pre-Pandemic and {weekly[ACUTE]:,.0f} Acute",
                 {"recovery_per_week": weekly[RECOVERY], "pre_per_week": weekly[PRE],
                  "acute_per_week": weekly[ACUTE]})


async def check_stories(db: AsyncSession, facility_id: uuid.UUID, params: Params) -> list[Check]:
    """BE-SEED-05. Needs a range that covers Pre-Pandemic, Acute Pandemic and Recovery."""
    days = await _phase_days(db, facility_id, params)
    groups = await _groups(db, facility_id, params)
    return [await story(db, facility_id, params, days, groups)
            for story in (_stockout_story, _expiry_story, _theatre_story)]
