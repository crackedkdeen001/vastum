"""Helpers for Phase 2 ledger tests: build and post stock events through the API."""
import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

LAGOS = ZoneInfo("Africa/Lagos")


def lagos_today() -> date:
    return datetime.now(LAGOS).date()


def iso(dt: datetime) -> str:
    return dt.isoformat()


def ago(**delta) -> str:
    return iso(datetime.now(UTC) - timedelta(**delta))


def event(type_: str, item, quantity: int, **fields) -> dict:
    payload = {
        "id": str(uuid.uuid4()),
        "type": type_,
        "item_id": str(item.id),
        "quantity": quantity,
        "occurred_at": ago(minutes=1),
    }
    for key, value in fields.items():
        payload[key] = str(value.id) if hasattr(value, "id") else value
    return payload


async def post_event(client, headers, payload: dict):
    return await client.post("/api/v1/events", json=payload, headers=headers)


async def post_ok(client, headers, payload: dict) -> list[dict]:
    response = await post_event(client, headers, payload)
    assert response.status_code == 201, response.text
    return response.json()["events"]


async def stock_in(client, headers, item, quantity: int, batch_number: str = "B1", *,
                   expiry: date | None = None, cost: int = 1_000, occurred_at: str | None = None,
                   **fields) -> dict:
    expiry = expiry if expiry is not None else lagos_today() + timedelta(days=365)
    payload = event("STOCK_IN", item, quantity, batch_number=batch_number,
                    expiry_date=expiry.isoformat(), unit_cost_kobo=cost, **fields)
    if occurred_at:
        payload["occurred_at"] = occurred_at
    events = await post_ok(client, headers, payload)
    assert events[0]["status"] == "ACCEPTED", events
    return events[0]


async def item_on_hand(client, headers, item) -> int:
    response = await client.get(f"/api/v1/stock?item_id={item.id}", headers=headers)
    assert response.status_code == 200, response.text
    rows = response.json()["data"]
    assert len(rows) == 1
    return rows[0]["on_hand"]


async def batch_on_hand(client, headers, item) -> dict[str, int]:
    response = await client.get(f"/api/v1/stock/{item.id}/batches?limit=200", headers=headers)
    assert response.status_code == 200, response.text
    return {b["batch_number"]: b["on_hand"] for b in response.json()["data"]}
