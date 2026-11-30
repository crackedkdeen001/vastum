"""PostgreSQL source adapter (psycopg 3, async). Read-only by construction."""
from contextlib import asynccontextmanager
from typing import Any

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from app.services.connections.base import (
    ConnectionParams,
    Cursor,
    TestResult,
    connection_failed,
    scrub,
    unknown_column,
    unknown_table,
)

_TABLES = """
    SELECT CASE WHEN table_schema = 'public' THEN table_name
                ELSE table_schema || '.' || table_name END AS name
    FROM information_schema.tables
    WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
      AND has_table_privilege(quote_ident(table_schema) || '.' || quote_ident(table_name),
                              'SELECT')
    ORDER BY 1
"""
_POWERFUL_ROLE = """
    SELECT rolsuper OR rolcreaterole OR rolcreatedb FROM pg_roles WHERE rolname = current_user
"""
_CAN_WRITE_A_TABLE = """
    SELECT EXISTS (
        SELECT 1 FROM information_schema.tables t
        WHERE t.table_schema NOT IN ('pg_catalog', 'information_schema')
          AND t.table_type = 'BASE TABLE'
          AND (has_table_privilege(quote_ident(t.table_schema) || '.' || quote_ident(t.table_name),
                                   'INSERT, UPDATE, DELETE, TRUNCATE')))
"""


class PostgresSource:
    def __init__(self, params: ConnectionParams):
        self.params = params

    @asynccontextmanager
    async def _session(self):
        p = self.params
        timeout_ms = int(p.timeout * 1000)
        try:
            conn = await psycopg.AsyncConnection.connect(
                host=p.host, port=p.port, dbname=p.database_name, user=p.username,
                password=p.password, connect_timeout=max(1, int(p.timeout)),
                options=f"-c default_transaction_read_only=on -c statement_timeout={timeout_ms}",
                row_factory=dict_row)
        except psycopg.Error as exc:
            raise connection_failed(f"Couldn't connect: {scrub(str(exc), p)}") from exc
        try:
            async with conn.transaction():
                await conn.execute("SET TRANSACTION READ ONLY")
                yield conn
        except psycopg.Error as exc:
            raise connection_failed(f"Query failed: {scrub(str(exc), p)}") from exc
        finally:
            await conn.close()

    async def session_is_read_only(self) -> bool:
        async with self._session() as conn:
            row = await (await conn.execute("SHOW transaction_read_only")).fetchone()
            return row["transaction_read_only"] == "on"

    async def test(self) -> TestResult:
        async with self._session() as conn:
            tables = [r["name"] for r in await (await conn.execute(_TABLES)).fetchall()]
            powerful = (await (await conn.execute(_POWERFUL_ROLE)).fetchone())
            writes = (await (await conn.execute(_CAN_WRITE_A_TABLE)).fetchone())
        role_powerful = bool(powerful and next(iter(powerful.values())))
        can_write = bool(next(iter(writes.values())))
        return TestResult(read_only=not (role_powerful or can_write), tables=tables)

    # ---- table access: names come only from the database's own catalogue ----------

    async def _table(self, conn, table: str) -> sql.Composable:
        names = [r["name"] for r in await (await conn.execute(_TABLES)).fetchall()]
        if table not in names:
            raise unknown_table()
        schema, _, name = table.rpartition(".")
        return sql.Identifier(schema, name) if schema else sql.Identifier(name)

    async def _columns(self, conn, table: str) -> list[str]:
        schema, _, name = table.rpartition(".")
        rows = await (await conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position",
            (schema or "public", name))).fetchall()
        return [r["column_name"] for r in rows]

    async def columns(self, table: str) -> list[str]:
        async with self._session() as conn:
            await self._table(conn, table)
            return await self._columns(conn, table)

    async def primary_key(self, table: str) -> list[str]:
        async with self._session() as conn:
            await self._table(conn, table)
            schema, _, name = table.rpartition(".")
            rows = await (await conn.execute("""
                SELECT a.attname AS name
                FROM pg_index i
                JOIN pg_class c ON c.oid = i.indrelid
                JOIN pg_namespace n ON n.oid = c.relnamespace
                JOIN LATERAL unnest(i.indkey) WITH ORDINALITY AS k(attnum, pos) ON true
                JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = k.attnum
                WHERE i.indisprimary AND n.nspname = %s AND c.relname = %s
                ORDER BY k.pos""", (schema or "public", name))).fetchall()
            return [r["name"] for r in rows]

    async def preview(self, table: str, limit: int) -> list[dict]:
        async with self._session() as conn:
            ident = await self._table(conn, table)
            query = sql.SQL("SELECT * FROM {} LIMIT %s").format(ident)
            return await (await conn.execute(query, (limit,))).fetchall()

    async def _checked(self, conn, table, columns, cursor_column, key_columns):
        ident = await self._table(conn, table)
        known = set(await self._columns(conn, table))
        for column in [*columns, cursor_column, *key_columns]:
            if column not in known:
                raise unknown_column(column)
        return ident

    async def fetch(self, table: str, columns: list[str], cursor_column: str,
                    key_columns: list[str], after: Cursor | None, limit: int,
                    since: tuple[str, Any] | None = None) -> list[dict]:
        async with self._session() as conn:
            ident = await self._checked(conn, table, columns, cursor_column, key_columns)
            order = [sql.Identifier(c) for c in (cursor_column, *key_columns)]
            where, params = [], []
            if after is not None:
                where.append(sql.SQL("({}) > ({})").format(
                    sql.SQL(", ").join(order), sql.SQL(", ").join(sql.Placeholder() * len(order))))
                params += [after.value, *after.key]
            if since is not None:
                if since[0] not in set(await self._columns(conn, table)):
                    raise unknown_column(since[0])
                where.append(sql.SQL("{} >= %s").format(sql.Identifier(since[0])))
                params.append(since[1])
            query = sql.SQL("SELECT {cols} FROM {table}{where} ORDER BY {order} LIMIT %s").format(
                cols=sql.SQL(", ").join(map(sql.Identifier, columns)), table=ident,
                where=(sql.SQL(" WHERE ") + sql.SQL(" AND ").join(where)) if where else sql.SQL(""),
                order=sql.SQL(", ").join(order))
            return await (await conn.execute(query, [*params, limit])).fetchall()

    async def fetch_window(self, table: str, columns: list[str], cursor_column: str,
                           key_columns: list[str], start: Any, until: Cursor,
                           limit: int) -> list[dict]:
        """Rows with cursor >= start, up to and including `until` (late-commit re-read)."""
        async with self._session() as conn:
            ident = await self._checked(conn, table, columns, cursor_column, key_columns)
            order = [sql.Identifier(c) for c in (cursor_column, *key_columns)]
            query = sql.SQL(
                "SELECT {cols} FROM {table} WHERE {cursor} >= %s AND ({order}) <= ({marks}) "
                "ORDER BY {order} LIMIT %s").format(
                cols=sql.SQL(", ").join(map(sql.Identifier, columns)), table=ident,
                cursor=sql.Identifier(cursor_column), order=sql.SQL(", ").join(order),
                marks=sql.SQL(", ").join(sql.Placeholder() * len(order)))
            return await (await conn.execute(
                query, [start, until.value, *until.key, limit])).fetchall()
