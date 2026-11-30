"""A stand-in hospital database: roles and tables in the local `source_db` (Phase 8 tests).

Tables are created and dropped per test and committed for real (the sync reads them over
its own connection), so they never share the app's rolled-back test transaction.
"""
import uuid
from contextlib import contextmanager

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

from app.core.config import get_settings

RO_USER, RO_PASSWORD = "vastum_src_ro", "Ro-S3cret!pw#1"
RW_USER, RW_PASSWORD = "vastum_src_rw", "Rw-S3cret!pw#2"
SOURCE_DB = "source_db"


def admin_dsn() -> str:
    url = make_url(get_settings().test_database_url)
    return (f"host={url.host or 'localhost'} port={url.port or 5432} dbname={SOURCE_DB} "
            f"user={url.username} password={url.password}")


def host_port() -> tuple[str, int]:
    url = make_url(get_settings().test_database_url)
    return url.host or "localhost", url.port or 5432


@contextmanager
def admin_conn():
    with psycopg.connect(admin_dsn(), autocommit=True) as conn:
        yield conn


def ensure_roles() -> None:
    with admin_conn() as conn:
        for user, password in ((RO_USER, RO_PASSWORD), (RW_USER, RW_PASSWORD)):
            exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (user,)).fetchone()
            if not exists:
                conn.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(user)))
            conn.execute(sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                sql.Identifier(user), sql.Literal(password)))
        conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}").format(
            sql.Identifier(SOURCE_DB), sql.Identifier(RO_USER), sql.Identifier(RW_USER)))
        conn.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}, {}").format(
            sql.Identifier(RO_USER), sql.Identifier(RW_USER)))


def set_password(user: str, password: str) -> None:
    with admin_conn() as conn:
        conn.execute(sql.SQL("ALTER ROLE {} WITH PASSWORD {}").format(
            sql.Identifier(user), sql.Literal(password)))


class SourceTable:
    """A hospital stock table: one row per stock movement."""

    COLUMNS = ("id", "updated_at", "txn_date", "item", "txn_type", "qty", "batch_no",
               "expiry", "unit_price", "ward")

    def __init__(self, name: str, primary_key: bool = True):
        self.name = name
        self.primary_key = primary_key

    def create(self) -> None:
        pk = "PRIMARY KEY" if self.primary_key else ""
        with admin_conn() as conn:
            conn.execute(sql.SQL("""
                CREATE TABLE {} (
                    id integer {pk},
                    updated_at timestamptz NOT NULL DEFAULT now(),
                    txn_date date NOT NULL,
                    item text NOT NULL,
                    txn_type text NOT NULL,
                    qty integer NOT NULL,
                    batch_no text,
                    expiry date,
                    unit_price numeric(12, 2),
                    ward text)""").format(sql.Identifier(self.name), pk=sql.SQL(pk)))
            conn.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(
                sql.Identifier(self.name), sql.Identifier(RO_USER)))
            conn.execute(sql.SQL("GRANT ALL ON {} TO {}").format(
                sql.Identifier(self.name), sql.Identifier(RW_USER)))

    def insert(self, *rows: dict) -> None:
        with admin_conn() as conn:
            for r in rows:
                cols = list(r)
                conn.execute(sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier(self.name), sql.SQL(", ").join(map(sql.Identifier, cols)),
                    sql.SQL(", ").join(sql.Placeholder() * len(cols))), [r[c] for c in cols])

    def execute(self, statement: str, params=()) -> None:
        with admin_conn() as conn:
            conn.execute(sql.SQL(statement).format(table=sql.Identifier(self.name)), params)

    def drop(self) -> None:
        with admin_conn() as conn:
            conn.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(self.name)))


def new_table(primary_key: bool = True) -> SourceTable:
    return SourceTable(f"moves_{uuid.uuid4().hex[:10]}", primary_key)


MAPPING = {"columns": {"occurred_at": "txn_date", "item_name": "item", "event_type": "txn_type",
                       "quantity": "qty", "batch_number": "batch_no", "expiry_date": "expiry",
                       "unit_cost": "unit_price", "department_name": "ward"}}


def disable_login(user: str) -> None:
    """Simulates the hospital rotating or revoking the account. Local Postgres often trusts
    localhost connections (any password works), so a password change alone would not fail;
    a role that cannot log in fails everywhere. ensure_roles() turns LOGIN back on."""
    with admin_conn() as conn:
        conn.execute(sql.SQL("ALTER ROLE {} NOLOGIN").format(sql.Identifier(user)))


def enable_login(user: str) -> None:
    with admin_conn() as conn:
        conn.execute(sql.SQL("ALTER ROLE {} LOGIN").format(sql.Identifier(user)))
