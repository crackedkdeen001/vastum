"""Helpers for Phase 3 sync tests."""
from tests.support.ledger_helpers import ago, event, post_ok, stock_in

DEVICE = "tablet-ward-3"


async def push(client, headers, events, device_id=DEVICE):
    return await client.post("/api/v1/sync/push", json={"device_id": device_id, "events": events},
                             headers=headers)


async def push_ok(client, headers, events, device_id=DEVICE) -> list[dict]:
    response = await push(client, headers, events, device_id)
    assert response.status_code == 200, response.text
    return response.json()["results"]


async def pull(client, headers, since=None):
    url = "/api/v1/sync/pull" + (f"?since={since}" if since else "")
    response = await client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def pull_all(client, headers, since=None) -> tuple[list[dict], str]:
    """Follow next_cursor to the end, as the client does. Returns (pages, cursor to store)."""
    pages = []
    while True:
        page = await pull(client, headers, since)
        pages.append(page)
        if page["next_cursor"] is None:
            return pages, page["cursor"]
        since = page["next_cursor"]


def ids(pages, key) -> list[str]:
    return [row["id"] for page in pages for row in page[key]]


async def make_conflict(client, headers, item, batch_number="CF"):
    """Stock 8 two days ago, 6 used an hour ago, then a late usage of 5 from yesterday:
    valid at its time (8 on hand) but the batch goes to -3 afterwards."""
    await stock_in(client, headers, item, 8, batch_number, occurred_at=ago(days=2))
    await post_ok(client, headers, {**event("USAGE", item, 6), "occurred_at": ago(hours=1)})
    late = {**event("USAGE", item, 5), "occurred_at": ago(days=1)}
    return (await push_ok(client, headers, [late]))[0]
