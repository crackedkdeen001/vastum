"""Helpers for Phase 4 analytics tests: Lagos-time event stamps, API calls, view reads."""
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import text

from tests.support.ledger_helpers import LAGOS, event, lagos_today, post_ok

FAR_EXPIRY = date(2031, 1, 1)


def lagos_at(day: date, hour: int = 12, minute: int = 0) -> str:
    """ISO timestamp (UTC) for a wall-clock time in Lagos on `day`."""
    return datetime.combine(day, time(hour, minute), LAGOS).astimezone(UTC).isoformat()


def utc_at(day: date, hour: int, minute: int = 0) -> str:
    return datetime.combine(day, time(hour, minute), UTC).isoformat()


def this_monday() -> date:
    """Start of the current Lagos week (weeks start on Monday)."""
    today = lagos_today()
    return today - timedelta(days=today.weekday())


async def log(client, headers, type_: str, item, quantity: int, when: str, **fields) -> dict:
    """Post one event at `when` and return its first stored part (accepted or rejected)."""
    events = await post_ok(client, headers, {**event(type_, item, quantity, **fields),
                                             "occurred_at": when})
    return events[0]


async def receive(client, headers, item, quantity: int, batch_number: str, when: str, *,
                  cost: int, expiry: date = FAR_EXPIRY, **fields) -> dict:
    stored = await log(client, headers, "STOCK_IN", item, quantity, when,
                       batch_number=batch_number, expiry_date=expiry.isoformat(),
                       unit_cost_kobo=cost, **fields)
    assert stored["status"] == "ACCEPTED", stored
    return stored


async def reverse(client, headers, event_id: str, note: str = "Logged by mistake") -> dict:
    response = await client.post(f"/api/v1/events/{event_id}/reverse", json={"note": note},
                                 headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def get_ok(client, headers, path: str, **params: Any) -> dict:
    response = await client.get(f"/api/v1{path}", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def summary(client, headers, start: date, end: date) -> dict:
    return await get_ok(client, headers, "/analytics/summary",
                        **{"from": start.isoformat(), "to": end.isoformat()})


async def view_rows(db, view: str, facility, where: str = "", order_by: str = "",
                    **params: Any) -> list[dict]:
    """Rows of a vw_* view for one facility, as dicts (read straight from the database)."""
    sql = f"SELECT * FROM {view} WHERE facility_id = :facility_id"
    if where:
        sql += f" AND ({where})"
    if order_by:
        sql += f" ORDER BY {order_by}"
    result = await db.execute(text(sql), {"facility_id": facility.id, **params})
    return [dict(row._mapping) for row in result]
