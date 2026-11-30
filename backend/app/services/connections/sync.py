"""BE-IMP-09..12: one sync run of a database link, the schedule, and failure handling.

Rows read from the source go through the same mapping and row checks as file import and
through the ledger (source = DB_SYNC). A row's event id is uuid5(connection, its key), so
re-reading a row never creates a second event. The stored cursor only moves when a run
succeeds.
"""
import datetime as dt
import json
import logging
import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from fastapi import BackgroundTasks
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import DecryptionError, decrypt_connection_secret
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.models.alert import Alert
from app.models.connection import DbConnection, SyncRun
from app.services.connections.base import ConnectionParams, Cursor, scrub
from app.services.connections.service import open_source
from app.services.imports.mapping import ColumnMapping, validate_mapping
from app.services.imports.reader import FileRow, ParsedFile
from app.services.imports.rows import PreparedRow
from app.services.imports.runner import report_entries, run_import
from app.services.ledger import Actor

log = logging.getLogger("app.connections")

MAX_ROWS_PER_RUN = 5_000
FIRST_SYNC_WINDOW = dt.timedelta(days=365)
LATE_COMMIT_WINDOW = dt.timedelta(minutes=10)
FAILURES_BEFORE_FAILING = 3
STALE_RUN = dt.timedelta(hours=1)
SYNC_NAMESPACE = uuid.UUID("2b0b7d36-1f5e-4d65-9a7e-4c1d8f0e7a31")


# ---- stored cursor (JSON with types, so it binds back as the right SQL type) -------

def _encode(value: Any) -> dict:
    if isinstance(value, dt.datetime):
        return {"t": "datetime", "v": value.isoformat()}
    if isinstance(value, dt.date):
        return {"t": "date", "v": value.isoformat()}
    if isinstance(value, Decimal):
        return {"t": "decimal", "v": str(value)}
    if isinstance(value, uuid.UUID):
        return {"t": "uuid", "v": str(value)}
    return {"t": "raw", "v": value}


def _decode(item: dict) -> Any:
    kind, value = item["t"], item["v"]
    return {"datetime": dt.datetime.fromisoformat, "date": dt.date.fromisoformat,
            "decimal": Decimal, "uuid": uuid.UUID}.get(kind, lambda v: v)(value)


def store_cursor(value: Any, key: list[Any]) -> dict:
    return {"value": _encode(value), "key": [_encode(k) for k in key]}


def load_cursor(stored: dict | None) -> Cursor | None:
    if not stored:
        return None
    return Cursor(value=_decode(stored["value"]), key=[_decode(k) for k in stored["key"]])


def params_for(conn: DbConnection) -> ConnectionParams:
    return ConnectionParams(db_type=conn.db_type, host=conn.host, port=conn.port,
                            database_name=conn.database_name, username=conn.username,
                            password=decrypt_connection_secret(conn.password_encrypted),
                            timeout=get_settings().db_link_timeout_seconds)


def row_event_id(connection_id: uuid.UUID, key: list[Any]) -> uuid.UUID:
    """BE-IMP-11: the same source row always maps to the same event."""
    return uuid.uuid5(SYNC_NAMESPACE,
                      f"{connection_id}:{json.dumps([_encode(k) for k in key], default=str)}")


# ---- claiming a run (no overlap per connection, BE-IMP-10) --------------------------

async def claim_run(db: AsyncSession, connection_id: uuid.UUID, trigger: str,
                    now: dt.datetime | None = None) -> SyncRun:
    now = now or dt.datetime.now(dt.UTC)
    conn = await db.get(DbConnection, connection_id)
    # A run left RUNNING by a crash or restart is closed so the connection is not stuck.
    await db.execute(update(SyncRun).where(
        SyncRun.connection_id == connection_id, SyncRun.status == "RUNNING",
        SyncRun.started_at < now - STALE_RUN).values(
        status="FAILED", finished_at=now,
        errors=[{"code": "INTERNAL_ERROR", "message": "The sync stopped unexpectedly"}]))
    run = SyncRun(facility_id=conn.facility_id, connection_id=connection_id, trigger=trigger,
                  status="RUNNING", started_at=now, errors=[])
    try:
        async with db.begin_nested():
            db.add(run)
            await db.flush()
    except IntegrityError as exc:  # uq_sync_run_running
        raise AppError("VALIDATION_ERROR", "A sync is already running for this connection",
                       status=409) from exc
    await db.commit()
    return run


# ---- one run ----------------------------------------------------------------------

async def perform_sync(db: AsyncSession, run_id: uuid.UUID, *, now: dt.datetime | None = None,
                       limit: int = MAX_ROWS_PER_RUN) -> SyncRun:
    now = now or dt.datetime.now(dt.UTC)
    run = await db.get(SyncRun, run_id)
    conn = await db.get(DbConnection, run.connection_id)
    connection_id, facility_id = conn.id, conn.facility_id
    try:
        outcome = await _read_and_apply(db, conn, now, limit)
    except Exception as exc:  # noqa: BLE001 - every failure is recorded on the run (IMP-12)
        await db.rollback()
        return await _record_failure(db, run_id, connection_id, facility_id, exc, now)

    run = await db.get(SyncRun, run_id, populate_existing=True)
    conn = await db.get(DbConnection, connection_id, populate_existing=True)
    result, rows_read, last = outcome
    errors, _ = report_entries(result)
    run.status, run.finished_at, run.rows_read = "SUCCEEDED", now, rows_read
    run.rows_imported = result.count("VALID")
    run.rows_rejected = result.count("INVALID")
    run.rows_duplicate = result.count("DUPLICATE")
    run.errors = errors[:100]
    if last is not None:
        conn.last_cursor = last
    conn.last_sync_at, conn.last_error = now, None
    if conn.status == "FAILING":  # BE-IMP-12: recovered
        conn.status = "ACTIVE"
        await db.execute(update(Alert).where(
            Alert.connection_id == connection_id, Alert.type == "CONNECTION_FAILING",
            Alert.is_read.is_(False)).values(is_read=True))
    await db.commit()
    log.info("sync succeeded: connection=%s read=%d imported=%d rejected=%d duplicate=%d",
             connection_id, run.rows_read, run.rows_imported, run.rows_rejected,
             run.rows_duplicate)
    return run


async def _read_and_apply(db: AsyncSession, conn: DbConnection, now: dt.datetime, limit: int):
    params = params_for(conn)
    source = await open_source(params)
    table_columns = await source.columns(conn.source_table)
    mapping = validate_mapping(ColumnMapping.model_validate(conn.column_mapping), table_columns)
    key_columns, cursor_column = list(conn.key_columns), conn.cursor_column
    wanted = list(dict.fromkeys([*mapping.columns.values(), *key_columns, cursor_column]))

    after = load_cursor(conn.last_cursor)
    # BE-IMP-09: history starts 12 months before the link was created. Applied on every
    # sync (not just the first), so old rows touched later never leak in.
    since = None
    if "occurred_at" in mapping.columns:
        since = (mapping.columns["occurred_at"], (conn.created_at - FIRST_SYNC_WINDOW).date())
    main = await source.fetch(conn.source_table, wanted, cursor_column, key_columns, after,
                              limit, since=since)
    late = []
    if after is not None and isinstance(after.value, dt.datetime):  # BE-IMP-09 re-read
        late = await source.fetch_window(conn.source_table, wanted, cursor_column, key_columns,
                                         start=after.value - LATE_COMMIT_WINDOW, until=after,
                                         limit=limit)

    rows, seen = [], set()
    for record in [*late, *main]:
        key = tuple(json.dumps(_encode(record[k]), default=str) for k in key_columns)
        if key not in seen:
            seen.add(key)
            rows.append(record)

    keys = {i: [r[k] for k in key_columns] for i, r in enumerate(rows, start=1)}
    parsed = ParsedFile(file_type="db", columns=wanted, header_row=0,
                        rows=[FileRow(row=i, values=[r[c] for c in wanted])
                              for i, r in enumerate(rows, start=1)])

    def event_id_for(p: PreparedRow) -> uuid.UUID:
        return row_event_id(conn.id, keys[p.row])

    def note_for(p: PreparedRow) -> str:
        return f"Synced from {conn.name}, key {', '.join(map(str, keys[p.row]))}"

    actor = Actor(user_id=conn.created_by, facility_id=conn.facility_id, role="admin")
    result = await run_import(db, actor=actor, file_name=conn.name, file_hash="", parsed=parsed,
                              mapping=mapping, dry_run=False, event_id_for=event_id_for,
                              note_for=note_for, source="DB_SYNC")
    last = None
    if main:
        tail = main[-1]
        last = store_cursor(tail[cursor_column], [tail[k] for k in key_columns])
    return result, len(rows), last


async def _record_failure(db: AsyncSession, run_id: uuid.UUID, connection_id: uuid.UUID,
                          facility_id: uuid.UUID, exc: Exception, now: dt.datetime) -> SyncRun:
    run = await db.get(SyncRun, run_id, populate_existing=True)
    conn = await db.get(DbConnection, connection_id, populate_existing=True)
    if isinstance(exc, AppError):
        message = exc.message
    else:
        log.exception("sync crashed: connection=%s", connection_id)
        message = f"Unexpected {type(exc).__name__}"
    try:
        message = scrub(message, params_for(conn))
    except DecryptionError:
        log.warning("connection %s password cannot be decrypted", connection_id)
    run.status, run.finished_at = "FAILED", now
    run.errors = [{"code": getattr(exc, "code", "INTERNAL_ERROR"), "message": message}]
    conn.last_sync_at, conn.last_error = now, message  # cursor deliberately untouched
    await db.flush()

    recent = list(await db.scalars(
        select(SyncRun.status).where(SyncRun.connection_id == connection_id)
        .order_by(SyncRun.started_at.desc(), SyncRun.created_at.desc())
        .limit(FAILURES_BEFORE_FAILING)))
    if len(recent) == FAILURES_BEFORE_FAILING and all(s == "FAILED" for s in recent):
        if conn.status != "PAUSED":
            conn.status = "FAILING"
        stmt = pg_insert(Alert).values(
            facility_id=facility_id, type="CONNECTION_FAILING", connection_id=connection_id,
            message=(f"The database link '{conn.name}' has failed "
                     f"{FAILURES_BEFORE_FAILING} times in a row: {message}"),
            is_read=False, created_at=func.clock_timestamp())
        await db.execute(stmt.on_conflict_do_update(
            index_elements=["facility_id", "type", "connection_id"],
            # Must match the partial index's predicate exactly (uq_alert_unread_connection).
            index_where=text("NOT is_read AND connection_id IS NOT NULL"),
            set_={"message": stmt.excluded.message, "updated_at": func.now()}))
    await db.commit()
    log.warning("sync failed: connection=%s error=%s", connection_id, message)
    return run


# ---- schedule (BE-IMP-10) --------------------------------------------------------------

async def due_connections(db: AsyncSession, now: dt.datetime) -> list[DbConnection]:
    interval = func.make_interval(0, 0, 0, 0, 0, DbConnection.sync_interval_minutes)
    running = select(SyncRun.connection_id).where(SyncRun.status == "RUNNING")
    return list(await db.scalars(
        select(DbConnection).where(
            DbConnection.status.in_(("ACTIVE", "FAILING")),
            or_(DbConnection.last_sync_at.is_(None),
                DbConnection.last_sync_at + interval <= now),
            DbConnection.id.not_in(running))
        .order_by(DbConnection.last_sync_at.asc().nulls_first(), DbConnection.id)))


async def run_due_connections() -> None:
    """Scheduler / CLI entry point: sync every due connection, one at a time."""
    now = dt.datetime.now(dt.UTC)
    try:
        async with SessionLocal() as db:
            ids = [c.id for c in await due_connections(db, now)]
        for connection_id in ids:
            async with SessionLocal() as db:
                try:
                    run = await claim_run(db, connection_id, "SCHEDULED")
                except AppError:
                    continue  # another instance got there first
                await perform_sync(db, run.id)
    except Exception:
        log.exception("scheduled connection sync failed")


async def _run_in_background(run_id: uuid.UUID) -> None:
    try:
        async with SessionLocal() as db:
            await perform_sync(db, run_id)
    except Exception:
        log.exception("background sync %s crashed", run_id)


def get_sync_trigger(background_tasks: BackgroundTasks) -> Callable[[uuid.UUID], None]:
    def trigger(run_id: uuid.UUID) -> None:
        background_tasks.add_task(_run_in_background, run_id)
    return trigger
