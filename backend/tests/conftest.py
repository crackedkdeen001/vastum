"""Shared async fixtures.

Each test runs inside one outer transaction on the test database that is rolled
back afterwards; code under test that commits only releases a SAVEPOINT.
"""
from collections.abc import AsyncIterator

import pytest
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from alembic import command
from app.core.config import get_settings
from app.core.db import get_db
from app.main import create_app
from app.services.connections.sync import get_sync_trigger
from app.services.email.dispatch import get_outbox_trigger
from tests.support.factories import headers_for, make_facility, make_user


@pytest.fixture(scope="session", autouse=True)
def migrated_test_db() -> str:
    # Sync fixture on purpose: alembic's async env.py calls asyncio.run(), which
    # must not run inside the test event loop.
    url = get_settings().test_database_url
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    return url


@pytest.fixture
async def connection(migrated_test_db: str) -> AsyncIterator[AsyncConnection]:
    # NullPool: each test owns a fresh connection bound to its own event loop.
    engine = create_async_engine(migrated_test_db, poolclass=NullPool,
                                 connect_args={"options": "-c timezone=UTC"})
    async with engine.connect() as conn:
        trans = await conn.begin()
        yield conn
        await trans.rollback()
    await engine.dispose()


@pytest.fixture
async def db(connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    session = AsyncSession(bind=connection, join_transaction_mode="create_savepoint",
                           expire_on_commit=False)
    yield session
    await session.close()


@pytest.fixture
def app(db: AsyncSession):
    application = create_app()

    async def _override_db():
        yield db

    application.dependency_overrides[get_db] = _override_db
    # BE-MAIL-01: record background delivery kicks instead of running them, so tests
    # never touch the real email provider or the app's own DB engine.
    triggered: list = []
    application.dependency_overrides[get_outbox_trigger] = lambda: triggered.append
    application.state.triggered = triggered
    # BE-API-35: record background sync kicks; tests run them inline with perform_sync.
    synced: list = []
    application.dependency_overrides[get_sync_trigger] = lambda: synced.append
    application.state.synced = synced
    return application


@pytest.fixture
async def client(app) -> AsyncIterator[AsyncClient]:
    # raise_app_exceptions=False so the 500 handler can be asserted on.
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


# ---- Phase 1: facility / user fixtures -------------------------------------

@pytest.fixture
async def facility(db):
    return await make_facility(db)


@pytest.fixture
async def other_facility(db):
    return await make_facility(db, name="Other Hospital")


@pytest.fixture
async def admin(db, facility):
    return await make_user(db, facility, "admin")


@pytest.fixture
async def logger_user(db, facility):
    return await make_user(db, facility, "logger")


@pytest.fixture
async def viewer(db, facility):
    return await make_user(db, facility, "viewer")


@pytest.fixture
def admin_headers(admin):
    return headers_for(admin)


@pytest.fixture
def logger_headers(logger_user):
    return headers_for(logger_user)


@pytest.fixture
def viewer_headers(viewer):
    return headers_for(viewer)


@pytest.fixture
async def other_admin_headers(db, other_facility):
    return headers_for(await make_user(db, other_facility, "admin"))


# ---- Phase 2: catalogue fixtures for ledger tests --------------------------
from tests.support.factories import make_department, make_item, make_supplier


@pytest.fixture
async def drug(db, facility):
    return await make_item(db, facility, "Ceftriaxone 1 g", category="drug")


@pytest.fixture
async def consumable(db, facility):
    return await make_item(db, facility, "Gloves (M)", category="consumable", base_unit="pair")


@pytest.fixture
async def emergency(db, facility):
    return await make_department(db, facility, "Emergency")


@pytest.fixture
async def pharmacy(db, facility):
    return await make_department(db, facility, "Pharmacy")


@pytest.fixture
async def supplier(db, facility):
    return await make_supplier(db, facility)


@pytest.fixture
async def other_item(db, other_facility):
    return await make_item(db, other_facility, "Foreign item", category="consumable")
