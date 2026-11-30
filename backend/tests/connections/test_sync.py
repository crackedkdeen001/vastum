"""BE-IMP-09..12, BE-API-35/36, BE-AC-10: running syncs."""
import datetime as dt
import uuid

from sqlalchemy import func, select

from app.models.alert import Alert
from app.models.connection import DbConnection
from app.models.event import StockEvent
from app.services.connections.sync import due_connections
from tests.support.connection_helpers import create_ok, sync
from tests.support.ledger_helpers import item_on_hand
from tests.support.source_db import RO_PASSWORD, RO_USER, disable_login, enable_login

TODAY = dt.date.today()


def _move(i, **extra):
    return {"id": i, "txn_date": TODAY - dt.timedelta(days=10), "item": "Gloves",
            "txn_type": "Received", "qty": 10, "batch_no": f"GL-{i}", "unit_price": "50.00",
            "ward": "Pharmacy", **extra}


async def _events(db, source="DB_SYNC"):
    return list(await db.scalars(select(StockEvent).where(StockEvent.source == source)
                                 .order_by(StockEvent.sync_seq)))


async def _conn(db, connection_id) -> DbConnection:
    return await db.get(DbConnection, uuid.UUID(str(connection_id)), populate_existing=True)


async def test_be_imp_09_first_sync_imports_last_12_months_as_db_sync(client, db, admin,
                                                                       admin_headers, creds,
                                                                       source_table):
    # Arrange
    source_table.insert(_move(1), _move(2, txn_date=TODAY - dt.timedelta(days=500)),
                        _move(3, txn_type="Issued", qty=4, batch_no=None))
    conn = await create_ok(client, admin_headers, creds, source_table)

    # Act
    run = await sync(db, conn["id"])

    # Assert
    assert (run.status, run.rows_read, run.rows_imported, run.rows_rejected) == (
        "SUCCEEDED", 2, 2, 0)
    events = await _events(db)
    assert [e.type for e in events] == ["STOCK_IN", "USAGE"]
    assert all(e.user_id == admin.id for e in events)
    assert events[0].note == "Synced from Pharmacy system, key 1"
    stored = await _conn(db, conn["id"])
    assert stored.last_cursor is not None and stored.last_sync_at is not None


async def test_be_ac_10_unchanged_table_imports_once_and_new_rows_arrive(client, db,
                                                                         admin_headers, creds,
                                                                         source_table):
    # Arrange
    source_table.insert(_move(1), _move(2))
    conn = await create_ok(client, admin_headers, creds, source_table)
    first = await sync(db, conn["id"])

    # Act
    second = await sync(db, conn["id"])
    source_table.insert(_move(3))
    third = await sync(db, conn["id"])

    # Assert
    assert first.rows_imported == 2
    assert second.rows_imported == 0
    assert (third.rows_imported, len(await _events(db))) == (1, 3)


async def test_be_imp_09_rows_sharing_a_cursor_value_are_not_lost_across_the_limit(
        client, db, admin_headers, creds, source_table):
    # Arrange: five rows with the same updated_at, read two per run
    same = dt.datetime.now(dt.UTC) - dt.timedelta(hours=2)
    source_table.insert(*[_move(i, updated_at=same) for i in range(1, 6)])
    conn = await create_ok(client, admin_headers, creds, source_table)

    # Act
    imported = [(await sync(db, conn["id"], limit=2)).rows_imported for _ in range(4)]

    # Assert
    assert sum(imported) == 5
    assert len(await _events(db)) == 5


async def test_be_imp_09_late_committed_row_within_10_minutes_is_caught(client, db,
                                                                        admin_headers, creds,
                                                                        source_table):
    # Arrange
    now = dt.datetime.now(dt.UTC)
    source_table.insert(_move(1, updated_at=now - dt.timedelta(minutes=1)))
    conn = await create_ok(client, admin_headers, creds, source_table)
    await sync(db, conn["id"])

    # Act: a row committed late, stamped before the stored cursor
    source_table.insert(_move(2, updated_at=now - dt.timedelta(minutes=5)),
                        _move(3, updated_at=now - dt.timedelta(minutes=30)))
    run = await sync(db, conn["id"])

    # Assert: inside the 10-minute window it arrives; older than that it does not
    imported_keys = sorted(e.note.rsplit(" ", 1)[-1] for e in await _events(db))
    assert imported_keys == ["1", "2"]
    assert run.rows_imported == 1


async def test_be_imp_09_edited_source_row_is_a_duplicate_not_an_edit(client, db, admin_headers,
                                                                      creds, source_table):
    # Arrange
    source_table.insert(_move(1, qty=10))
    conn = await create_ok(client, admin_headers, creds, source_table)
    await sync(db, conn["id"])
    source_table.execute("UPDATE {table} SET qty = 99, updated_at = now() WHERE id = 1")

    # Act
    run = await sync(db, conn["id"])

    # Assert
    assert (run.rows_imported, run.rows_duplicate) == (0, 1)
    assert [e.quantity for e in await _events(db)] == [10]


async def test_be_imp_04_rejected_source_rows_are_reported(client, db, admin_headers, creds,
                                                           source_table):
    # Arrange
    source_table.insert(_move(1, qty=5), _move(2, txn_type="Issued", qty=50, batch_no=None))
    conn = await create_ok(client, admin_headers, creds, source_table)

    # Act
    run = await sync(db, conn["id"])

    # Assert
    assert (run.rows_imported, run.rows_rejected) == (1, 1)
    assert run.errors[0]["code"] == "INSUFFICIENT_STOCK"
    assert run.errors[0]["values"]["id"] == 2


async def test_be_imp_12_failed_run_keeps_cursor_and_hides_password(client, db, admin_headers,
                                                                    creds, source_table):
    # Arrange
    source_table.insert(_move(1))
    conn = await create_ok(client, admin_headers, creds, source_table)
    await sync(db, conn["id"])
    cursor = (await _conn(db, conn["id"])).last_cursor
    disable_login(RO_USER)

    # Act
    run = await sync(db, conn["id"])

    # Assert
    stored = await _conn(db, conn["id"])
    assert run.status == "FAILED"
    assert stored.last_cursor == cursor
    assert stored.last_error and RO_PASSWORD not in stored.last_error
    assert RO_PASSWORD not in str(run.errors)
    assert stored.status == "ACTIVE"  # one failure is not FAILING yet


async def test_be_imp_12_three_failures_mark_failing_then_success_recovers(client, db,
                                                                           admin_headers, creds,
                                                                           source_table):
    # Arrange
    source_table.insert(_move(1))
    conn = await create_ok(client, admin_headers, creds, source_table)
    disable_login(RO_USER)

    # Act
    for _ in range(3):
        await sync(db, conn["id"])
    failing = await _conn(db, conn["id"])
    status_after_failures = failing.status  # same ORM object is updated by the recovery
    alerts = list(await db.scalars(select(Alert).where(Alert.connection_id == failing.id)))
    alert_state = [(a.type, a.is_read) for a in alerts]
    enable_login(RO_USER)
    recovered_run = await sync(db, conn["id"])

    # Assert
    assert status_after_failures == "FAILING"
    assert alert_state == [("CONNECTION_FAILING", False)]
    assert recovered_run.status == "SUCCEEDED"
    assert (await _conn(db, conn["id"])).status == "ACTIVE"
    for a in alerts:
        await db.refresh(a)
    assert all(a.is_read for a in alerts)


async def test_be_api_35_manual_sync_returns_running_and_refuses_overlap(client, app, db,
                                                                         admin_headers, creds,
                                                                         source_table):
    # Arrange
    conn = await create_ok(client, admin_headers, creds, source_table)
    url = f"/api/v1/connections/{conn['id']}/sync"

    # Act
    first = await client.post(url, headers=admin_headers)
    second = await client.post(url, headers=admin_headers)

    # Assert
    assert first.status_code == 200
    assert (first.json()["status"], first.json()["trigger"]) == ("RUNNING", "MANUAL")
    assert second.status_code == 409
    assert app.state.synced == [uuid.UUID(first.json()["id"])]


async def test_be_api_36_runs_are_listed_newest_first(client, db, admin_headers, creds,
                                                      source_table):
    # Arrange
    source_table.insert(_move(1))
    conn = await create_ok(client, admin_headers, creds, source_table)
    first = await sync(db, conn["id"])
    second = await sync(db, conn["id"])

    # Act
    body = (await client.get(f"/api/v1/connections/{conn['id']}/runs",
                             headers=admin_headers)).json()

    # Assert
    assert [r["id"] for r in body["data"]] == [str(second.id), str(first.id)]
    assert body["data"][1]["rows_imported"] == 1


async def test_be_imp_10_only_due_active_or_failing_connections_run(client, db, admin_headers,
                                                                    creds, source_table):
    # Arrange
    now = dt.datetime.now(dt.UTC)
    never = await create_ok(client, admin_headers, creds, source_table, name="never synced")
    recent = await create_ok(client, admin_headers, creds, source_table, name="recent")
    paused = await create_ok(client, admin_headers, creds, source_table, name="paused")
    (await _conn(db, recent["id"])).last_sync_at = now - dt.timedelta(minutes=30)
    (await _conn(db, paused["id"])).status = "PAUSED"
    await db.flush()

    # Act
    due = await due_connections(db, now)

    # Assert
    assert [str(c.id) for c in due] == [never["id"]]


async def test_be_imp_05_synced_stock_lands_in_stock_totals(client, db, admin_headers, creds,
                                                            source_table, facility):
    # Arrange
    source_table.insert(_move(1, qty=40), _move(2, txn_type="Issued", qty=15, batch_no=None))
    conn = await create_ok(client, admin_headers, creds, source_table)

    # Act
    await sync(db, conn["id"])

    # Assert
    from app.models.catalogue import Item
    gloves = await db.scalar(select(Item).where(Item.facility_id == facility.id))
    assert await item_on_hand(client, admin_headers, gloves) == 25
    assert await db.scalar(select(func.count()).select_from(StockEvent)) == 2


async def test_regression_rows_older_than_the_window_never_arrive_on_later_syncs(
        client, db, admin_headers, creds, source_table):
    # Bug (found in the live check): the 12-month window only applied to the first sync, so
    # an old row whose updated_at came after the stored cursor was imported on the next sync.
    # Arrange
    source_table.insert(_move(1))
    conn = await create_ok(client, admin_headers, creds, source_table)
    await sync(db, conn["id"])
    source_table.insert(_move(2, txn_date=TODAY - dt.timedelta(days=700), item="Old Stock"),
                        _move(3))

    # Act
    run = await sync(db, conn["id"])

    # Assert
    assert run.rows_imported == 1
    assert sorted(e.note.rsplit(" ", 1)[-1] for e in await _events(db)) == ["1", "3"]
