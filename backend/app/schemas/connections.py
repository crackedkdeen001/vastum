import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field, SecretStr

from app.schemas.common import ORMModel, UTCDateTime
from app.services.imports.mapping import ColumnMapping

DbType = Literal["POSTGRESQL", "MYSQL"]


class Credentials(BaseModel):
    db_type: DbType
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(ge=1, le=65535)
    database_name: str = Field(min_length=1, max_length=255)
    username: str = Field(min_length=1, max_length=255)
    password: SecretStr = Field(max_length=500)  # write-only; SecretStr never prints it


class TestOut(BaseModel):
    ok: bool
    read_only: bool
    tables: list[str]


class PreviewIn(Credentials):
    source_table: str = Field(min_length=1, max_length=255)


class PreviewOut(BaseModel):
    columns: list[str]
    rows: list[dict[str, Any]]
    primary_key: list[str]
    suggested_mapping: dict[str, str]


class ConnectionIn(Credentials):
    name: str = Field(min_length=1, max_length=200)
    source_table: str = Field(min_length=1, max_length=255)
    column_mapping: ColumnMapping
    key_columns: list[str] | None = None  # default: the table's primary key
    cursor_column: str = Field(min_length=1, max_length=255)
    sync_interval_minutes: int = Field(360, ge=60, le=10_080)


class ConnectionPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    column_mapping: ColumnMapping | None = None
    key_columns: list[str] | None = None
    cursor_column: str | None = Field(None, min_length=1, max_length=255)
    sync_interval_minutes: int | None = Field(None, ge=60, le=10_080)
    status: Literal["ACTIVE", "PAUSED"] | None = None
    host: str | None = Field(None, min_length=1, max_length=255)
    port: int | None = Field(None, ge=1, le=65535)
    database_name: str | None = Field(None, min_length=1, max_length=255)
    username: str | None = Field(None, min_length=1, max_length=255)
    password: SecretStr | None = Field(None, max_length=500)


class ConnectionOut(ORMModel):
    """BE-API-34. The password is never part of any response (BE-IMP-13)."""
    id: uuid.UUID
    name: str
    db_type: DbType
    host: str
    port: int
    database_name: str
    username: str
    source_table: str
    column_mapping: dict[str, Any]
    key_columns: list[str]
    cursor_column: str
    sync_interval_minutes: int
    status: str
    last_sync_at: UTCDateTime | None
    last_error: str | None
    created_at: UTCDateTime


class SyncRunOut(ORMModel):
    id: uuid.UUID
    connection_id: uuid.UUID
    trigger: str
    status: str
    started_at: UTCDateTime
    finished_at: UTCDateTime | None
    rows_read: int
    rows_imported: int
    rows_rejected: int
    rows_duplicate: int
    errors: list[dict]
