"""Fixtures for Phase 8: a stand-in hospital database in the local source_db."""
import pytest

from app.core.config import get_settings
from app.services.connections import sync as sync_module
from tests.support.source_db import (
    RO_PASSWORD,
    RO_USER,
    SOURCE_DB,
    ensure_roles,
    host_port,
    new_table,
)


@pytest.fixture(autouse=True)
def short_link_timeout(monkeypatch):
    monkeypatch.setattr(get_settings(), "db_link_timeout_seconds", 3.0)


@pytest.fixture
def source_roles():
    ensure_roles()  # also resets both passwords


@pytest.fixture
def source_table(source_roles):
    table = new_table()
    table.create()
    yield table
    table.drop()


@pytest.fixture
def creds():
    def build(user=RO_USER, password=RO_PASSWORD, database=SOURCE_DB, **overrides):
        host, port = host_port()
        return {"db_type": "POSTGRESQL", "host": host, "port": port, "database_name": database,
                "username": user, "password": password, **overrides}
    return build


@pytest.fixture
def sync_now(monkeypatch):
    """Background syncs are recorded, then run inline by the test with its own session."""
    return sync_module
