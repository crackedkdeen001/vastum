"""MySQL source adapter with a fake PyMySQL driver (no MySQL server in local dev/CI)."""
import pymysql
import pytest

from app.core.errors import AppError
from app.services.connections.base import ConnectionParams, Cursor
from app.services.connections.mysql import MySQLSource, grants_allow_writes

PASSWORD = "My-S3cret!pw"
PARAMS = ConnectionParams(db_type="MYSQL", host="db.hospital.ng", port=3306,
                          database_name="hosp", username="reader", password=PASSWORD,
                          timeout=10.0)


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self._result = []

    def execute(self, query, params=None):
        self.conn.executed.append((" ".join(query.split()), params))
        self._result = self.conn.respond(query, params)

    def fetchall(self):
        return list(self._result)

    def fetchone(self):
        return self._result[0] if self._result else None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeConnection:
    def __init__(self, respond):
        self.respond = respond
        self.executed: list[tuple[str, object]] = []
        self.closed = False

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.executed.append(("COMMIT", None))

    def rollback(self):
        self.executed.append(("ROLLBACK", None))

    def close(self):
        self.closed = True


def _responder(grants=("GRANT USAGE ON *.* TO `reader`@`%`",
                       "GRANT SELECT ON `hosp`.* TO `reader`@`%`"),
               tables=("stock_moves",), columns=("id", "updated_at", "item"), pk=("id",),
               rows=()):
    def respond(query, params):
        q = " ".join(query.split()).upper()
        if q.startswith("SHOW GRANTS"):
            return [{"g": g} for g in grants]
        if "INFORMATION_SCHEMA.TABLES" in q:
            return [{"name": t} for t in tables]
        if "INFORMATION_SCHEMA.COLUMNS" in q:
            return [{"name": c} for c in columns]
        if "KEY_COLUMN_USAGE" in q:
            return [{"name": c} for c in pk]
        if q.startswith("SELECT"):
            return list(rows)
        return []
    return respond


def _source(**responder_args):
    holder = {}

    def connect(**kwargs):
        holder["kwargs"] = kwargs
        holder["conn"] = FakeConnection(_responder(**responder_args))
        return holder["conn"]

    return MySQLSource(PARAMS, connect=connect), holder


@pytest.mark.parametrize("grants, writes", [
    (["GRANT USAGE ON *.* TO `r`@`%`", "GRANT SELECT ON `hosp`.* TO `r`@`%`"], False),
    (["GRANT SELECT, SHOW VIEW ON `hosp`.* TO `r`@`%`"], False),
    (["GRANT SELECT, INSERT ON `hosp`.`stock` TO `r`@`%`"], True),
    (["GRANT ALL PRIVILEGES ON *.* TO `root`@`localhost` WITH GRANT OPTION"], True),
    (["GRANT UPDATE (qty) ON `hosp`.`stock` TO `r`@`%`"], True),
    (["GRANT SELECT ON `hosp`.* TO `r`@`%`", "GRANT DELETE ON `hosp`.`log` TO `r`@`%`"], True),
])
def test_be_imp_07_mysql_grant_parsing(grants, writes):
    # Arrange / Act / Assert
    assert grants_allow_writes(grants) is writes


async def test_be_imp_07_mysql_test_reports_read_only_and_tables():
    # Arrange
    source, holder = _source()

    # Act
    result = await source.test()

    # Assert
    assert (result.read_only, result.tables) == (True, ["stock_moves"])
    kwargs = holder["kwargs"]
    assert (kwargs["host"], kwargs["port"], kwargs["database"], kwargs["connect_timeout"]) == (
        "db.hospital.ng", 3306, "hosp", 10)
    assert holder["conn"].closed


async def test_be_imp_07_mysql_writer_is_not_read_only():
    # Arrange
    source, _ = _source(grants=["GRANT SELECT, INSERT ON `hosp`.* TO `reader`@`%`"])

    # Act
    result = await source.test()

    # Assert
    assert result.read_only is False


async def test_be_imp_13_mysql_fetch_is_quoted_parameterised_and_read_only():
    # Arrange
    source, holder = _source(columns=("id", "updated_at", "it`em"), rows=[{"id": 4}])

    # Act
    rows = await source.fetch("stock_moves", ["id", "it`em"], "updated_at", ["id"],
                              Cursor(value="2026-09-01 12:00:00", key=[3]), limit=50)

    # Assert
    assert rows == [{"id": 4}]
    executed = holder["conn"].executed
    statements = [q for q, _ in executed]
    select = next((q, p) for q, p in executed if q.startswith("SELECT `id`"))
    assert statements.index("START TRANSACTION READ ONLY") < statements.index(select[0])
    assert select[0] == ("SELECT `id`, `it``em` FROM `stock_moves` "
                         "WHERE (`updated_at`, `id`) > (%s, %s) "
                         "ORDER BY `updated_at`, `id` LIMIT %s")
    assert select[1] == ["2026-09-01 12:00:00", 3, 50]


async def test_be_imp_13_mysql_unknown_table_or_column_is_refused():
    # Arrange
    source, _ = _source()

    # Act / Assert
    with pytest.raises(AppError, match="table"):
        await source.columns("stock_moves`; DROP TABLE x; --")
    with pytest.raises(AppError, match="column"):
        await source.fetch("stock_moves", ["id", "secret_col"], "updated_at", ["id"], None, 5)


async def test_be_imp_07_mysql_connection_error_never_shows_the_password():
    # Arrange
    def connect(**kwargs):
        raise pymysql.err.OperationalError(1045, f"Access denied for user 'reader' ({PASSWORD})")

    # Act
    with pytest.raises(AppError) as exc:
        await MySQLSource(PARAMS, connect=connect).test()

    # Assert
    assert exc.value.code == "CONNECTION_FAILED"
    assert PASSWORD not in exc.value.message
