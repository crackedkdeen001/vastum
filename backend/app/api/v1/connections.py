"""BE-API-32..36: direct database link (admin only)."""
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import decrypt_connection_secret, encrypt_connection_secret
from app.core.db import get_db
from app.core.deps import AdminOnly
from app.core.errors import AppError
from app.core.pagination import PageParams, keyset_page
from app.models.connection import DbConnection, SyncRun
from app.models.user import User
from app.schemas.connections import (
    ConnectionIn,
    ConnectionOut,
    ConnectionPatch,
    Credentials,
    PreviewIn,
    PreviewOut,
    SyncRunOut,
    TestOut,
)
from app.services.connections.base import ConnectionParams
from app.services.connections.service import open_source, preview_table, test_connection
from app.services.connections.sync import claim_run, get_sync_trigger
from app.services.imports.mapping import ColumnMapping, validate_mapping

router = APIRouter(tags=["connections"])


def _params(creds: Credentials | DbConnection, password: str) -> ConnectionParams:
    return ConnectionParams(db_type=creds.db_type, host=creds.host, port=creds.port,
                            database_name=creds.database_name, username=creds.username,
                            password=password, timeout=get_settings().db_link_timeout_seconds)


async def _own(db: AsyncSession, connection_id: uuid.UUID, admin: User) -> DbConnection:
    conn = await db.get(DbConnection, connection_id)
    if conn is None or conn.facility_id != admin.facility_id:
        raise AppError("NOT_FOUND", "Connection not found", status=404)
    return conn


async def _validate_setup(params: ConnectionParams, table: str, mapping: ColumnMapping,
                          key_columns: list[str] | None, cursor_column: str
                          ) -> tuple[ColumnMapping, list[str]]:
    """Read-only test, table, mapping, key and cursor checks before saving."""
    await test_connection(params)
    source = await open_source(params)
    columns = await source.columns(table)
    resolved = validate_mapping(mapping, columns)
    if cursor_column not in columns:
        raise AppError("VALIDATION_ERROR", f"Cursor column '{cursor_column}' isn't in the table",
                       status=422, details={"field": "cursor_column"})
    keys = key_columns or await source.primary_key(table)
    if not keys:
        raise AppError("VALIDATION_ERROR",
                       "This table has no primary key. Choose the column(s) that identify a row.",
                       status=422, details={"field": "key_columns"})
    missing = [k for k in keys if k not in columns]
    if missing:
        raise AppError("VALIDATION_ERROR", f"Key column '{missing[0]}' isn't in the table",
                       status=422, details={"field": "key_columns"})
    return resolved, keys


@router.post("/connections/test", response_model=TestOut)
async def test(body: Credentials, admin: User = AdminOnly):
    result = await test_connection(_params(body, body.password.get_secret_value()))
    return TestOut(ok=True, read_only=result.read_only, tables=result.tables)


@router.post("/connections/preview", response_model=PreviewOut)
async def preview(body: PreviewIn, admin: User = AdminOnly):
    result = await preview_table(_params(body, body.password.get_secret_value()),
                                 body.source_table)
    return PreviewOut(columns=result.columns, rows=result.rows,
                      primary_key=result.primary_key, suggested_mapping=result.suggested_mapping)


@router.post("/connections", status_code=201, response_model=ConnectionOut)
async def create(body: ConnectionIn, admin: User = AdminOnly,
                 db: AsyncSession = Depends(get_db)):
    password = body.password.get_secret_value()
    _, keys = await _validate_setup(_params(body, password), body.source_table,
                                      body.column_mapping, body.key_columns,
                                      body.cursor_column)
    conn = DbConnection(
        facility_id=admin.facility_id, created_by=admin.id, name=body.name,
        db_type=body.db_type, host=body.host, port=body.port, database_name=body.database_name,
        username=body.username, password_encrypted=encrypt_connection_secret(password),
        source_table=body.source_table, column_mapping=body.column_mapping.model_dump(),
        key_columns=keys, cursor_column=body.cursor_column,
        sync_interval_minutes=body.sync_interval_minutes, status="ACTIVE")
    db.add(conn)
    await db.commit()
    await db.refresh(conn)
    return ConnectionOut.model_validate(conn)


@router.get("/connections")
async def list_connections(page: PageParams = Depends(), admin: User = AdminOnly,
                           db: AsyncSession = Depends(get_db)):
    stmt = select(DbConnection).where(DbConnection.facility_id == admin.facility_id)
    rows, next_cursor = await keyset_page(db, stmt, [DbConnection.created_at, DbConnection.id],
                                          [datetime.fromisoformat, uuid.UUID], page)
    return {"data": [ConnectionOut.model_validate(r[0]) for r in rows],
            "next_cursor": next_cursor}


@router.patch("/connections/{connection_id}", response_model=ConnectionOut)
async def update(connection_id: uuid.UUID, body: ConnectionPatch, admin: User = AdminOnly,
                 db: AsyncSession = Depends(get_db)):
    conn = await _own(db, connection_id, admin)
    changes = body.model_dump(exclude_unset=True)
    credentials = {"host", "port", "database_name", "username", "password"} & set(changes)
    setup = {"column_mapping", "key_columns", "cursor_column"} & set(changes)
    if credentials or setup:
        # Re-test before saving anything (BE-API-34): credentials, mapping, key, cursor.
        password = (body.password.get_secret_value() if body.password is not None
                    else decrypt_connection_secret(conn.password_encrypted))
        candidate = Credentials(
            db_type=conn.db_type, host=changes.get("host", conn.host),
            port=changes.get("port", conn.port),
            database_name=changes.get("database_name", conn.database_name),
            username=changes.get("username", conn.username), password=password)
        mapping = body.column_mapping or ColumnMapping.model_validate(conn.column_mapping)
        _, keys = await _validate_setup(
            _params(candidate, password), conn.source_table, mapping,
            changes.get("key_columns", conn.key_columns),
            changes.get("cursor_column", conn.cursor_column))
        for field in ("host", "port", "database_name", "username"):
            if field in changes:
                setattr(conn, field, changes[field])
        if body.password is not None:
            conn.password_encrypted = encrypt_connection_secret(password)
        if body.column_mapping is not None:
            conn.column_mapping = body.column_mapping.model_dump()
        conn.key_columns = keys
        if "cursor_column" in changes and changes["cursor_column"] != conn.cursor_column:
            conn.cursor_column, conn.last_cursor = changes["cursor_column"], None
    for field in ("name", "sync_interval_minutes", "status"):
        if changes.get(field) is not None:
            setattr(conn, field, changes[field])
    await db.commit()
    await db.refresh(conn)
    return ConnectionOut.model_validate(conn)


@router.post("/connections/{connection_id}/sync", response_model=SyncRunOut)
async def sync_now(connection_id: uuid.UUID, admin: User = AdminOnly,
                   db: AsyncSession = Depends(get_db), trigger=Depends(get_sync_trigger)):
    conn = await _own(db, connection_id, admin)
    run = await claim_run(db, conn.id, "MANUAL")
    trigger(run.id)  # runs in the background; poll GET /connections/{id}/runs
    return SyncRunOut.model_validate(run)


@router.get("/connections/{connection_id}/runs")
async def list_runs(connection_id: uuid.UUID, page: PageParams = Depends(),
                    admin: User = AdminOnly, db: AsyncSession = Depends(get_db)):
    await _own(db, connection_id, admin)
    stmt = select(SyncRun).where(SyncRun.connection_id == connection_id)
    rows, next_cursor = await keyset_page(db, stmt, [SyncRun.started_at, SyncRun.id],
                                          [datetime.fromisoformat, uuid.UUID], page,
                                          descending=True)
    return {"data": [SyncRunOut.model_validate(r[0]) for r in rows], "next_cursor": next_cursor}
