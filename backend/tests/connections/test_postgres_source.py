"""PostgreSQL source adapter against a real database (BE-IMP-07/08/09)."""
import datetime as dt

import pytest

from app.core.errors import AppError
from app.services.connections.base import ConnectionParams, Cursor
from app.services.connections.postgres import PostgresSource
from tests.support.source_db import (
    RO_PASSWORD,
    RO_USER,
    RW_PASSWORD,
    RW_USER,
    SOURCE_DB,
    host_port,
    new_table,
)


def _params(user=RO_USER, password=RO_PASSWORD, database=SOURCE_DB, port=None):
    host, default_port = host_port()
    return ConnectionParams(db_type="POSTGRESQL", host=host, port=port or default_port,
                            database_name=database, username=user, password=password,
                            timeout=3.0)


def _row(i, **extra):
    return {"id": i, "txn_date": dt.date(2026, 9, 1), "item": "Gloves", "txn_type": "Received",
            "qty": 10, "batch_no": f"B{i}", "unit_price": "50.00", "ward": "Pharmacy", **extra}


async def test_be_imp_07_read_only_account_passes_and_lists_tables(source_table):
    # Arrange
    source = PostgresSource(_params())

    # Act
    result = await source.test()

    # Assert
    assert result.read_only is True
    assert source_table.name in result.tables


async def test_be_imp_07_read_write_account_is_not_read_only(source_table):
    # Arrange
    source = PostgresSource(_params(RW_USER, RW_PASSWORD))

    # Act
    result = await source.test()

    # Assert
    assert result.read_only is False


@pytest.mark.parametrize("kind", ["password", "port", "database"])
async def test_be_imp_07_bad_credentials_or_address_are_connection_failed(source_roles, kind):
    # Arrange
    # (an unknown user: local Postgres may trust localhost, accepting any password)
    params = {"password": _params(user="no_such_role", password="wrong-password"),
              "port": _params(port=1),
              "database": _params(database="no_such_db")}[kind]

    # Act
    with pytest.raises(AppError) as exc:
        await PostgresSource(params).test()

    # Assert
    assert exc.value.code == "CONNECTION_FAILED"
    assert RO_PASSWORD not in exc.value.message and "wrong-password" not in exc.value.message


async def test_be_imp_08_columns_primary_key_and_preview(source_table):
    # Arrange
    source_table.insert(*[_row(i) for i in range(1, 26)])
    source = PostgresSource(_params())

    # Act
    columns = await source.columns(source_table.name)
    key = await source.primary_key(source_table.name)
    rows = await source.preview(source_table.name, 20)

    # Assert
    assert columns == list(source_table.COLUMNS)
    assert key == ["id"]
    assert len(rows) == 20
    assert rows[0]["item"] == "Gloves"


async def test_be_imp_08_composite_primary_key_is_detected(source_roles):
    # Arrange
    table = new_table(primary_key=False)
    table.create()
    try:
        table.execute("ALTER TABLE {table} ADD PRIMARY KEY (item, id)")
        source = PostgresSource(_params())

        # Act
        key = await source.primary_key(table.name)
    finally:
        table.drop()

    # Assert
    assert key == ["item", "id"]


async def test_be_imp_08_table_without_primary_key_has_none(source_roles):
    # Arrange
    table = new_table(primary_key=False)
    table.create()
    try:
        # Act
        key = await PostgresSource(_params()).primary_key(table.name)
    finally:
        table.drop()

    # Assert
    assert key == []


async def test_be_imp_08_unknown_table_is_refused(source_table):
    # Arrange / Act
    with pytest.raises(AppError) as exc:
        await PostgresSource(_params()).columns('nope"; DROP TABLE x; --')

    # Assert
    assert exc.value.code == "VALIDATION_ERROR"


async def test_be_imp_09_fetch_pages_by_cursor_then_key_without_skipping_ties(source_table):
    # Arrange: five rows share the same updated_at; read two at a time
    same = dt.datetime(2026, 9, 1, 12, tzinfo=dt.UTC)
    source_table.insert(*[_row(i, updated_at=same) for i in range(1, 6)])
    source = PostgresSource(_params())
    columns = ["id", "updated_at", "item"]
    seen, after = [], None

    # Act
    while True:
        page = await source.fetch(source_table.name, columns, "updated_at", ["id"], after,
                                  limit=2)
        if not page:
            break
        seen += [r["id"] for r in page]
        after = Cursor(value=page[-1]["updated_at"], key=[page[-1]["id"]])

    # Assert
    assert seen == [1, 2, 3, 4, 5]


async def test_be_imp_09_fetch_can_filter_by_a_since_column(source_table):
    # Arrange
    source_table.insert(_row(1, txn_date=dt.date(2024, 1, 1)), _row(2, txn_date=dt.date(2026, 9, 1)))

    # Act
    rows = await PostgresSource(_params()).fetch(
        source_table.name, ["id"], "updated_at", ["id"], None, limit=10,
        since=("txn_date", dt.date(2025, 12, 1)))

    # Assert
    assert [r["id"] for r in rows] == [2]


async def test_be_imp_09_window_re_reads_rows_up_to_the_cursor(source_table):
    # Arrange
    t = dt.datetime(2026, 9, 1, 12, tzinfo=dt.UTC)
    source_table.insert(_row(1, updated_at=t - dt.timedelta(minutes=30)),
                        _row(2, updated_at=t - dt.timedelta(minutes=5)),
                        _row(3, updated_at=t), _row(4, updated_at=t + dt.timedelta(minutes=1)))

    # Act
    rows = await PostgresSource(_params()).fetch_window(
        source_table.name, ["id"], "updated_at", ["id"], start=t - dt.timedelta(minutes=10),
        until=Cursor(value=t, key=[3]), limit=100)

    # Assert
    assert [r["id"] for r in rows] == [2, 3]


async def test_be_imp_13_queries_run_read_only_even_for_a_writer(source_table):
    # Arrange: the read-write role, through the adapter's own session
    source = PostgresSource(_params(RW_USER, RW_PASSWORD))

    # Act
    read_only = await source.session_is_read_only()

    # Assert
    assert read_only is True
