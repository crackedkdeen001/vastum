"""Connection operations used by the API and the sync: test, preview, adapter choice."""
from collections.abc import Callable
from dataclasses import dataclass

from app.core.errors import AppError
from app.services.connections.base import ConnectionParams, SourceAdapter, TestResult
from app.services.connections.mysql import MySQLSource
from app.services.connections.postgres import PostgresSource
from app.services.imports.mapping import suggest_mapping
from app.services.imports.rows import json_value

# Strategy registry: one adapter class per database type (tests can swap entries).
ADAPTERS: dict[str, Callable[[ConnectionParams], SourceAdapter]] = {
    "POSTGRESQL": PostgresSource,
    "MYSQL": MySQLSource,
}


@dataclass(frozen=True)
class Preview:
    columns: list[str]
    rows: list[dict]
    primary_key: list[str]
    suggested_mapping: dict[str, str]


async def open_source(params: ConnectionParams) -> SourceAdapter:
    """The adapter for this database type. SSRF protection (an address guard) is deferred:
    see BE-IMP-13 and the open risks in PLAN.md."""
    return ADAPTERS[params.db_type](params)


async def test_connection(params: ConnectionParams) -> TestResult:
    """BE-IMP-07: refuses accounts that can write."""
    result = await (await open_source(params)).test()
    if not result.read_only:
        raise AppError("NOT_READ_ONLY",
                       "This account can change data. Give Vastum a read-only account.",
                       status=422)
    return result


async def preview_table(params: ConnectionParams, table: str) -> Preview:
    """BE-IMP-08."""
    await test_connection(params)
    source = await open_source(params)
    columns = await source.columns(table)
    rows = await source.preview(table, 20)
    return Preview(columns=columns,
                   rows=[{k: json_value(v) for k, v in r.items()} for r in rows],
                   primary_key=await source.primary_key(table),
                   suggested_mapping=suggest_mapping(columns))
