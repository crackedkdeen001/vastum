"""Helpers for Phase 6 AI tests: a small ledger history in complete Lagos weeks."""
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select

from app.models.ai import AiJob, Recommendation
from app.services.ai.job import perform_job, start_job
from tests.support.analytics_helpers import lagos_at, log, receive, this_monday
from tests.support.factories import make_department, make_item
from tests.support.ledger_helpers import lagos_today


def week_day(weeks_back: int, weekday: int = 2) -> date:
    """A day `weeks_back` complete weeks before this Lagos week (Monday = 0)."""
    return this_monday() - timedelta(weeks=weeks_back) + timedelta(days=weekday)


@dataclass
class History:
    ceftriaxone: object  # expiry pile-up and overstock
    gloves: object       # low stock: reorder
    saline: object       # waste spike in Emergency
    emergency: object


async def build_history(client, headers, db, facility) -> History:
    """Ten complete weeks of activity, hand-sized so each rule fires:
      Ceftriaxone: 200 in at ₦500, expiring in 20 days; 7 used a week for 9 weeks → 137 left,
                   only 20 usable before expiry → EXPIRY_RISK; 137 > 12 × 7 → OVERSTOCK
      Gloves:      100 in, 10 used a week for 9 weeks → 10 left, lead 14 days → REORDER 60
                   (the delivery week counts as a week of 0 usage, so safety stock is 8)
      Saline:      1,000 in at ₦100; 100 wasted in Emergency last week (₦10,000) after
                   8 clean weeks → WASTE_ANOMALY
    """
    emergency = await make_department(db, facility, "Emergency")
    ceftriaxone = await make_item(db, facility, "Ceftriaxone 1 g", lead_time_days=7)
    gloves = await make_item(db, facility, "Gloves", category="consumable",
                             lead_time_days=14, pack_size=10)
    saline = await make_item(db, facility, "Saline 500 ml", lead_time_days=7)
    start = lagos_at(week_day(10, 0), 9)
    await receive(client, headers, ceftriaxone, 200, "CF-1", start, cost=50_000,
                  expiry=lagos_today() + timedelta(days=20))
    await receive(client, headers, gloves, 100, "GL-1", start, cost=2_000)
    await receive(client, headers, saline, 1_000, "SL-1", start, cost=10_000)
    for weeks_back in range(9, 0, -1):
        when = lagos_at(week_day(weeks_back))
        await log(client, headers, "USAGE", ceftriaxone, 7, when, department_id=str(emergency.id))
        await log(client, headers, "USAGE", gloves, 10, when, department_id=str(emergency.id))
    await log(client, headers, "WASTE", saline, 100, lagos_at(week_day(1)),
              department_id=str(emergency.id), waste_reason="DAMAGED")
    return History(ceftriaxone, gloves, saline, emergency)


async def run_job(db, facility, explainer=None, as_of=None, user=None) -> AiJob:
    job = await start_job(db, facility.id, "MANUAL", user.id if user else None)
    return await perform_job(db, job.id, explainer=explainer, as_of=as_of)


async def recommendations(db, facility, status: str | None = "OPEN") -> list[Recommendation]:
    stmt = select(Recommendation).where(Recommendation.facility_id == facility.id)
    if status:
        stmt = stmt.where(Recommendation.status == status)
    return list(await db.scalars(stmt.order_by(Recommendation.type, Recommendation.id)))


def by_type(recs, type_: str, item=None) -> list:
    return [r for r in recs if r.type == type_ and (item is None or r.item_id == item.id)]
