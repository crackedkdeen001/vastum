"""What every source database adapter offers (strategy pattern: PostgreSQL, MySQL)."""
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.core.errors import AppError


@dataclass(frozen=True)
class ConnectionParams:
    db_type: str
    host: str
    port: int
    database_name: str
    username: str
    password: str = field(repr=False)  # never in reprs, logs or tracebacks
    timeout: float = 10.0


@dataclass(frozen=True)
class TestResult:
    read_only: bool
    tables: list[str]


@dataclass(frozen=True)
class Cursor:
    """Position in the source table: the cursor column's value and the row's key."""
    value: Any
    key: list[Any]


class SourceAdapter(Protocol):
    async def test(self) -> TestResult: ...
    async def columns(self, table: str) -> list[str]: ...
    async def primary_key(self, table: str) -> list[str]: ...
    async def preview(self, table: str, limit: int) -> list[dict]: ...
    async def fetch(self, table: str, columns: list[str], cursor_column: str,
                    key_columns: list[str], after: Cursor | None, limit: int,
                    since: tuple[str, Any] | None = None) -> list[dict]: ...
    async def fetch_window(self, table: str, columns: list[str], cursor_column: str,
                           key_columns: list[str], start: Any, until: Cursor,
                           limit: int) -> list[dict]: ...


def connection_failed(message: str) -> AppError:
    return AppError("CONNECTION_FAILED", message, status=422)


def scrub(text: str, params: ConnectionParams) -> str:
    """Driver messages must never carry the password (BE-IMP-13, BE-AC-11)."""
    if params.password:
        text = text.replace(params.password, "[redacted]")
    return " ".join(text.split())[:300]


def unknown_table() -> AppError:
    return AppError("VALIDATION_ERROR", "That table doesn't exist or this account can't read it",
                    status=422, details={"field": "source_table"})


def unknown_column(name: str) -> AppError:
    return AppError("VALIDATION_ERROR", f"Unknown column '{name}' in the source table",
                    status=422, details={"field": "columns"})
