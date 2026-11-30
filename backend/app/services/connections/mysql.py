"""MySQL source adapter (PyMySQL in a worker thread). Read-only by construction."""
import re
from collections.abc import Callable
from typing import Any

import pymysql
from anyio import to_thread

from app.services.connections.base import (
    ConnectionParams,
    Cursor,
    TestResult,
    connection_failed,
    scrub,
    unknown_column,
    unknown_table,
)

# Any of these in SHOW GRANTS means the account can change data or schema.
_WRITE_PRIVILEGES = {
    "ALL", "ALL PRIVILEGES", "INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "ALTER", "INDEX",
    "TRIGGER", "CREATE VIEW", "CREATE ROUTINE", "ALTER ROUTINE", "EVENT", "REFERENCES",
    "CREATE TEMPORARY TABLES", "LOCK TABLES", "FILE", "SUPER", "CREATE USER", "GRANT OPTION",
}
_GRANT = re.compile(r"^\s*GRANT\s+(.*?)\s+ON\s+", re.IGNORECASE | re.DOTALL)


def grants_allow_writes(grants: list[str]) -> bool:
    for line in grants:
        match = _GRANT.match(line)
        if not match:
            continue
        # "SELECT, UPDATE (qty)" -> {"SELECT", "UPDATE"}
        privileges = {re.sub(r"\s*\(.*?\)", "", p).strip().upper()
                      for p in match.group(1).split(",")}
        if privileges & _WRITE_PRIVILEGES:
            return True
        if "WITH GRANT OPTION" in line.upper():
            return True
    return False


def _quote(name: str) -> str:
    return "`" + name.replace("`", "``") + "`"


class MySQLSource:
    def __init__(self, params: ConnectionParams, connect: Callable[..., Any] = pymysql.connect):
        self.params = params
        self._connect = connect

    def _open(self):
        p = self.params
        timeout = max(1, int(p.timeout))
        try:
            return self._connect(host=p.host, port=p.port, user=p.username, password=p.password,
                                 database=p.database_name, connect_timeout=timeout,
                                 read_timeout=timeout, write_timeout=timeout,
                                 cursorclass=pymysql.cursors.DictCursor, autocommit=False)
        except pymysql.MySQLError as exc:
            raise connection_failed(f"Couldn't connect: {scrub(str(exc), p)}") from exc

    def _run(self, work: Callable[[Any], Any]) -> Any:
        conn = self._open()
        try:
            with conn.cursor() as cur:
                cur.execute("START TRANSACTION READ ONLY")
                result = work(cur)
            conn.commit()
            return result
        except pymysql.MySQLError as exc:
            conn.rollback()
            raise connection_failed(f"Query failed: {scrub(str(exc), self.params)}") from exc
        finally:
            conn.close()

    async def _call(self, work: Callable[[Any], Any]) -> Any:
        return await to_thread.run_sync(self._run, work)

    @staticmethod
    def _tables(cur) -> list[str]:
        cur.execute("SELECT table_name AS name FROM information_schema.tables "
                    "WHERE table_schema = DATABASE() ORDER BY table_name")
        return [r["name"] for r in cur.fetchall()]

    @staticmethod
    def _columns(cur, table: str) -> list[str]:
        cur.execute("SELECT column_name AS name FROM information_schema.columns "
                    "WHERE table_schema = DATABASE() AND table_name = %s "
                    "ORDER BY ordinal_position", (table,))
        return [r["name"] for r in cur.fetchall()]

    def _require_table(self, cur, table: str) -> None:
        if table not in self._tables(cur):
            raise unknown_table()

    async def test(self) -> TestResult:
        def work(cur):
            cur.execute("SHOW GRANTS FOR CURRENT_USER()")
            grants = [next(iter(r.values())) for r in cur.fetchall()]
            return TestResult(read_only=not grants_allow_writes(grants), tables=self._tables(cur))
        return await self._call(work)

    async def columns(self, table: str) -> list[str]:
        def work(cur):
            self._require_table(cur, table)
            return self._columns(cur, table)
        return await self._call(work)

    async def primary_key(self, table: str) -> list[str]:
        def work(cur):
            self._require_table(cur, table)
            cur.execute("SELECT column_name AS name FROM information_schema.key_column_usage "
                        "WHERE table_schema = DATABASE() AND table_name = %s "
                        "AND constraint_name = 'PRIMARY' ORDER BY ordinal_position", (table,))
            return [r["name"] for r in cur.fetchall()]
        return await self._call(work)

    async def preview(self, table: str, limit: int) -> list[dict]:
        def work(cur):
            self._require_table(cur, table)
            cur.execute(f"SELECT * FROM {_quote(table)} LIMIT %s", (limit,))
            return cur.fetchall()
        return await self._call(work)

    def _check(self, cur, table, names) -> None:
        self._require_table(cur, table)
        known = set(self._columns(cur, table))
        for name in names:
            if name not in known:
                raise unknown_column(name)

    async def fetch(self, table: str, columns: list[str], cursor_column: str,
                    key_columns: list[str], after: Cursor | None, limit: int,
                    since: tuple[str, Any] | None = None) -> list[dict]:
        order = [cursor_column, *key_columns]

        def work(cur):
            self._check(cur, table, [*columns, *order, *([since[0]] if since else [])])
            where, params = [], []
            if after is not None:
                where.append(f"({', '.join(map(_quote, order))}) > "
                             f"({', '.join(['%s'] * len(order))})")
                params += [after.value, *after.key]
            if since is not None:
                where.append(f"{_quote(since[0])} >= %s")
                params.append(since[1])
            query = (f"SELECT {', '.join(map(_quote, columns))} FROM {_quote(table)}"
                     + (f" WHERE {' AND '.join(where)}" if where else "")
                     + f" ORDER BY {', '.join(map(_quote, order))} LIMIT %s")
            cur.execute(query, [*params, limit])
            return cur.fetchall()
        return await self._call(work)

    async def fetch_window(self, table: str, columns: list[str], cursor_column: str,
                           key_columns: list[str], start: Any, until: Cursor,
                           limit: int) -> list[dict]:
        order = [cursor_column, *key_columns]

        def work(cur):
            self._check(cur, table, [*columns, *order])
            query = (f"SELECT {', '.join(map(_quote, columns))} FROM {_quote(table)} "
                     f"WHERE {_quote(cursor_column)} >= %s AND "
                     f"({', '.join(map(_quote, order))}) <= ({', '.join(['%s'] * len(order))}) "
                     f"ORDER BY {', '.join(map(_quote, order))} LIMIT %s")
            cur.execute(query, [start, until.value, *until.key, limit])
            return cur.fetchall()
        return await self._call(work)
