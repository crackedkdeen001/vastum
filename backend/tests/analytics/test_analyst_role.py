"""BE-VIEW: the analyst's read-only database role sees the vw_* views and nothing else.

Roles are cluster-wide, so every test works inside the test transaction (rolled back) and
switches identity with SET ROLE. Local Postgres trusts localhost, so these tests prove what
the role may read (a permission error on base tables), not that its password is checked.
"""
import logging
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.services.analyst_role import ANALYST_ROLE, provision_analyst_role
from tests.analytics.test_views import ANALYTICS_VIEWS

BASE_TABLES = ["stock_event", "batch", "item", "department", "facility", "app_user",
               "invitation", "db_connection", "ledger_effective_event"]


async def _role_exists(connection) -> bool:
    return bool(await connection.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :r"),
                                        {"r": ANALYST_ROLE}))


async def _become(connection, role: str) -> None:
    await connection.execute(text(f'GRANT "{role}" TO CURRENT_USER WITH SET TRUE'))
    await connection.execute(text(f'SET ROLE "{role}"'))


async def _can_select(connection, relation: str) -> bool:
    try:
        async with connection.begin_nested():
            await connection.execute(text(f"SELECT * FROM {relation} LIMIT 1"))
        return True
    except ProgrammingError as exc:
        assert "permission denied" in str(exc.orig)
        return False


async def test_be_view_analyst_role_reads_every_view_but_no_base_table(connection, march):
    # Arrange
    created = await connection.run_sync(provision_analyst_role, "s3cret-Analyst!")
    await _become(connection, ANALYST_ROLE)

    # Act
    views = {v: await _can_select(connection, v) for v in ANALYTICS_VIEWS}
    tables = {t: await _can_select(connection, t) for t in BASE_TABLES}
    rows = await connection.scalar(text("SELECT COUNT(*) FROM vw_event_valued"))
    await connection.execute(text("RESET ROLE"))

    # Assert
    assert created is True
    assert views == dict.fromkeys(ANALYTICS_VIEWS, True)
    assert tables == dict.fromkeys(BASE_TABLES, False)
    assert rows >= 8  # the march fixture's events, read through the view


async def test_be_view_analyst_role_can_log_in_and_is_read_only(connection):
    # Arrange
    await connection.run_sync(provision_analyst_role, "s3cret-Analyst!")

    # Act
    can_login = await connection.scalar(text(
        "SELECT rolcanlogin FROM pg_roles WHERE rolname = :r"), {"r": ANALYST_ROLE})
    settings = await connection.scalar(text(
        "SELECT s.setconfig FROM pg_db_role_setting s JOIN pg_roles r ON r.oid = s.setrole "
        "WHERE r.rolname = :r AND s.setdatabase = 0"), {"r": ANALYST_ROLE})

    # Assert
    assert can_login is True
    assert "default_transaction_read_only=on" in settings


async def test_be_view_analyst_role_cannot_write_base_tables(connection):
    # Arrange
    await connection.run_sync(provision_analyst_role, "s3cret-Analyst!")
    await _become(connection, ANALYST_ROLE)

    # Act
    with pytest.raises(ProgrammingError) as denied:
        async with connection.begin_nested():
            await connection.execute(text("UPDATE item SET name = name"))
    await connection.execute(text("RESET ROLE"))

    # Assert
    assert "permission denied" in str(denied.value.orig)


async def test_be_view_analyst_role_provisioning_is_repeatable_and_quotes_password(connection):
    # Arrange
    tricky = "it's a 'quoted' pa$$word; DROP TABLE item; --"

    # Act
    first = await connection.run_sync(provision_analyst_role, tricky)
    second = await connection.run_sync(provision_analyst_role, tricky)

    # Assert
    assert (first, second) == (True, True)
    assert await connection.scalar(text("SELECT to_regclass('item') IS NOT NULL"))


async def test_be_view_analyst_role_skipped_without_password(connection):
    # Arrange
    existed = await _role_exists(connection)

    # Act
    created = await connection.run_sync(provision_analyst_role, "")

    # Assert
    assert created is False
    assert await _role_exists(connection) == existed


async def test_be_view_analyst_role_without_createrole_warns_instead_of_failing(connection,
                                                                              caplog):
    # Arrange: act as a user like Render's, which cannot create roles.
    if await _role_exists(connection):
        pytest.skip("analyst_ro already exists in this cluster")
    plain = f"p4_plain_{uuid.uuid4().hex[:8]}"
    await connection.execute(text(f'CREATE ROLE "{plain}" NOLOGIN NOCREATEROLE'))
    await _become(connection, plain)

    # Act
    with caplog.at_level(logging.WARNING, logger="app.analyst_role"):
        created = await connection.run_sync(provision_analyst_role, "s3cret-Analyst!")
    await connection.execute(text("RESET ROLE"))

    # Assert
    assert created is False
    assert not await _role_exists(connection)
    assert any("CREATEROLE" in r.getMessage() for r in caplog.records)
    assert all("s3cret" not in r.getMessage() for r in caplog.records)
