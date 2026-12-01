"""The data analyst's read-only database role (BE-VIEW, DA-DSH): SELECT on the vw_* views only.

Views run with their owner's privileges, so the role needs no grant on any base table and
cannot read one. Called by migration 0008 (and by any later migration that adds a view)
with a *sync* connection; it is safe to run repeatedly.
"""
import logging

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError

log = logging.getLogger("app.analyst_role")

ANALYST_ROLE = "analyst_ro"
_PASSWORD_SETTING = "vastum.analyst_password"


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _try(conn: Connection, sql: str, what: str) -> bool:
    """Run one statement in a savepoint; on a permission problem warn and carry on."""
    try:
        with conn.begin_nested():
            conn.execute(text(sql))
        return True
    except DBAPIError as exc:
        log.warning("Analyst role: could not %s (%s)", what, type(exc.orig).__name__)
        return False


def analyst_views(conn: Connection) -> list[str]:
    return list(conn.execute(text(
        "SELECT viewname FROM pg_views WHERE schemaname = current_schema() "
        "AND viewname LIKE 'vw\\_%' ORDER BY viewname")).scalars())


def provision_analyst_role(conn: Connection, password: str) -> bool:
    """Create (or update) `analyst_ro` and grant it SELECT on every vw_* view.

    Returns False, without failing, when no password is configured or when the database
    user may not create roles (e.g. managed Postgres); a warning says what to do instead.
    """
    if not password:
        return False
    exists = bool(conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"),
                               {"r": ANALYST_ROLE}).scalar())
    if not exists:
        can_create = conn.execute(text(
            "SELECT rolcreaterole OR rolsuper FROM pg_roles WHERE rolname = current_user"
        )).scalar()
        if not can_create:
            log.warning(
                "Analyst role %s not created: the database user lacks CREATEROLE. Create it "
                "by hand (CREATE ROLE %s LOGIN PASSWORD ...), then re-run the grants with "
                "app.services.analyst_role.provision_analyst_role.", ANALYST_ROLE, ANALYST_ROLE)
            return False

    # The password travels as a bound parameter and is quoted by the server, never
    # spliced into SQL text here; the setting is transaction-local and wiped straight after.
    conn.execute(text(f"SELECT set_config('{_PASSWORD_SETTING}', :pw, true)"), {"pw": password})
    verb = "ALTER" if exists else "CREATE"
    try:
        set_password = (
            f"DO $$ BEGIN EXECUTE '{verb} ROLE {ANALYST_ROLE} LOGIN PASSWORD ' || "
            f"quote_literal(current_setting('{_PASSWORD_SETTING}')); END $$")
        if exists:
            _try(conn, set_password, "update its password")
        else:
            conn.execute(text(set_password))
    finally:
        conn.execute(text(f"SELECT set_config('{_PASSWORD_SETTING}', '', true)"))

    _try(conn, f"ALTER ROLE {ANALYST_ROLE} SET default_transaction_read_only = on",
         "make it read-only by default")
    database = conn.execute(text("SELECT current_database()")).scalar()
    _try(conn, f"GRANT CONNECT ON DATABASE {_quote_ident(database)} TO {ANALYST_ROLE}",
         "grant CONNECT")
    schema = conn.execute(text("SELECT current_schema()")).scalar()
    _try(conn, f"GRANT USAGE ON SCHEMA {_quote_ident(schema)} TO {ANALYST_ROLE}",
         "grant schema USAGE")
    for view in analyst_views(conn):
        conn.execute(text(f"GRANT SELECT ON {_quote_ident(view)} TO {ANALYST_ROLE}"))
    return True
