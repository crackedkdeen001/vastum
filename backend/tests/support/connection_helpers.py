"""Helpers for Phase 8 API and sync tests."""
import uuid

from app.services.connections.sync import claim_run, perform_sync
from tests.support.source_db import MAPPING


async def create_connection(client, headers, creds, table, **overrides):
    body = {**creds(), "name": "Pharmacy system", "source_table": table.name,
            "column_mapping": MAPPING, "cursor_column": "updated_at", **overrides}
    return await client.post("/api/v1/connections", json=body, headers=headers)


async def create_ok(client, headers, creds, table, **overrides) -> dict:
    response = await create_connection(client, headers, creds, table, **overrides)
    assert response.status_code == 201, response.text
    return response.json()


async def sync(db, connection_id, trigger="MANUAL", **kwargs):
    """Claim and run one sync inline, as the background task would."""
    run = await claim_run(db, uuid.UUID(str(connection_id)), trigger)
    return await perform_sync(db, run.id, **kwargs)
