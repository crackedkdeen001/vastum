"""The seed generator against the real ledger (BE-SEED-01..04) and the demo reset."""
import time
import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.core.security import verify_password
from app.models.alert import Alert
from app.models.batch import Batch
from app.models.catalogue import Department, Item, Supplier
from app.models.event import StockEvent
from app.models.facility import Facility
from app.models.user import User
from app.schemas.auth import password_problems
from app.schemas.events import EventIn
from app.seed.generator import (
    DEMO_FACILITY_NAME,
    DEMO_SYSTEM_CODE,
    DEMO_USERS,
    SeedError,
    demo_facility,
    generate,
    reset_demo,
)
from app.seed.params import DEPARTMENTS, load_params
from app.seed.simulation import Knobs
from app.seed.validation import negative_batches
from app.services.ledger import Actor, apply_event
from tests.support.factories import make_user

KNOBS = Knobs(0.4, 0.55)
SHORT = {"start": date(2019, 1, 1), "end": date(2019, 1, 20)}


async def _snapshot(db, facility_id) -> list[tuple]:
    rows = await db.execute(
        select(StockEvent.id, StockEvent.type, StockEvent.quantity, StockEvent.occurred_at,
               StockEvent.status, StockEvent.reject_reason, StockEvent.waste_reason,
               Batch.batch_number, Batch.unit_cost_kobo, Batch.expiry_date, Department.name,
               Item.name, StockEvent.group_id)
        .join(Batch, Batch.id == StockEvent.batch_id, isouter=True)
        .join(Department, Department.id == StockEvent.department_id, isouter=True)
        .join(Item, Item.id == StockEvent.item_id)
        .where(StockEvent.facility_id == facility_id)
        .order_by(StockEvent.occurred_at, StockEvent.id))
    return [tuple(r) for r in rows]


async def test_be_seed_01_creates_facility_departments_users_and_full_catalogue(db):
    # Act
    report = await generate(db, seed=42, knobs=KNOBS, **SHORT)

    # Assert
    facility = await db.get(Facility, report.facility_id)
    assert facility.name == DEMO_FACILITY_NAME == "Demo General Hospital, Lagos"
    assert facility.system_code == DEMO_SYSTEM_CODE == "NGA-R01"
    assert (facility.timezone, facility.currency) == ("Africa/Lagos", "NGN")
    departments = (await db.scalars(select(Department.name)
                                    .where(Department.facility_id == facility.id))).all()
    assert sorted(departments) == sorted(DEPARTMENTS)
    items = (await db.scalars(select(Item).where(Item.facility_id == facility.id))).all()
    assert 40 <= len(items) <= 60
    assert {i.category for i in items} == {"drug", "consumable", "reagent", "equipment",
                                           "other"}
    gloves = next(i for i in items if i.name == "Examination gloves (medium)")
    assert (gloves.pack_size, gloves.lead_time_days, gloves.shelf_life_days) == (100, 7, 1825)
    assert gloves.waste_weight_grams == 8 and gloves.reorder_level > 0
    suppliers = await db.scalar(select(func.count()).select_from(Supplier)
                                .where(Supplier.facility_id == facility.id))
    assert suppliers == 3


async def test_be_seed_01_three_users_one_per_role_with_policy_passwords(db):
    # Act
    report = await generate(db, seed=42, knobs=KNOBS, items_limit=5, **SHORT)

    # Assert
    users = (await db.scalars(select(User).where(User.facility_id == report.facility_id))).all()
    assert sorted(u.role for u in users) == ["admin", "logger", "viewer"]
    for demo in DEMO_USERS:
        user = next(u for u in users if u.email == demo.email)
        assert user.role == demo.role and user.is_active
        assert password_problems(demo.password) == []
        assert verify_password(user.password_hash, demo.password)


async def test_be_seed_03_every_event_gets_the_status_the_plan_expects(db):
    # Act
    report = await generate(db, seed=42, knobs=KNOBS, items_limit=12,
                            start=date(2019, 10, 1), end=date(2020, 9, 30))

    # Assert
    assert report.mismatches == []
    assert report.planned == report.applied
    reasons = (await db.execute(
        select(StockEvent.type, StockEvent.reject_reason).distinct()
        .where(StockEvent.facility_id == report.facility_id,
               StockEvent.status == "REJECTED"))).all()
    assert reasons == [("USAGE", "INSUFFICIENT_STOCK")]  # only the planted stockout attempts
    assert report.rejected_by_reason["INSUFFICIENT_STOCK"] > 0


async def test_be_seed_03_accepted_stock_never_goes_negative_and_no_conflicts(db):
    # Act
    report = await generate(db, seed=7, knobs=KNOBS, items_limit=12,
                            start=date(2019, 10, 1), end=date(2020, 9, 30))

    # Assert
    assert await negative_batches(db, report.facility_id) == 0
    conflicts = await db.scalar(select(func.count()).select_from(Alert)
                                .where(Alert.facility_id == report.facility_id))
    assert conflicts == 0


async def test_be_seed_03_events_are_marked_as_imported_seed_data(db):
    # Act
    report = await generate(db, seed=42, knobs=KNOBS, items_limit=5, **SHORT)

    # Assert
    rows = (await db.execute(
        select(StockEvent.source, StockEvent.client_device_id, User.role).distinct()
        .join(User, User.id == StockEvent.user_id)
        .where(StockEvent.facility_id == report.facility_id))).all()
    assert {(source, device) for source, device, _ in rows} == {("IMPORT", "seed-42")}
    assert {role for _, _, role in rows} == {"admin", "logger"}


async def test_be_seed_04_same_seed_gives_identical_events(db):
    # Arrange
    first = await generate(db, seed=42, knobs=KNOBS, items_limit=8, **SHORT)
    before = await _snapshot(db, first.facility_id)
    await reset_demo(db)

    # Act
    second = await generate(db, seed=42, knobs=KNOBS, items_limit=8, **SHORT)
    after = await _snapshot(db, second.facility_id)

    # Assert
    assert second.facility_id == first.facility_id
    assert len(before) > 50
    assert after == before


async def test_be_seed_04_different_seed_gives_different_events(db):
    # Arrange
    first = await generate(db, seed=1, knobs=KNOBS, items_limit=8, **SHORT)
    before = await _snapshot(db, first.facility_id)
    await reset_demo(db)

    # Act
    second = await generate(db, seed=2, knobs=KNOBS, items_limit=8, **SHORT)
    after = await _snapshot(db, second.facility_id)

    # Assert
    assert {r[0] for r in after}.isdisjoint({r[0] for r in before})
    assert [r[2] for r in after] != [r[2] for r in before]


async def test_be_seed_04_knobs_default_to_calibration(db):
    # Act: no knobs given, so the generator calibrates (DA-SYN-08) for these items
    report = await generate(db, seed=42, items_limit=6, **SHORT)

    # Assert
    assert 0.0 <= report.knobs.general <= 1.0
    assert 0.0 <= report.knobs.theatre <= 1.0


async def test_be_seed_refuses_to_run_twice_without_reset(db):
    # Arrange
    await generate(db, seed=42, knobs=KNOBS, items_limit=3, **SHORT)

    # Act / Assert
    with pytest.raises(SeedError, match="--reset"):
        await generate(db, seed=42, knobs=KNOBS, items_limit=3, **SHORT)


async def test_be_seed_refuses_when_a_demo_email_belongs_to_another_facility(db, facility):
    # Arrange
    await make_user(db, facility, "admin", email=DEMO_USERS[0].email)

    # Act / Assert
    with pytest.raises(SeedError, match=DEMO_USERS[0].email):
        await generate(db, seed=42, knobs=KNOBS, items_limit=3, **SHORT)


async def test_be_seed_reset_removes_only_the_demo_facility(db, facility, admin, consumable,
                                                            emergency):
    # Arrange: another facility with its own events
    actor = Actor(user_id=admin.id, facility_id=facility.id, role="admin")
    for type_, qty, extra in (("STOCK_IN", 50, {"batch_number": "X1", "unit_cost_kobo": 100}),
                              ("USAGE", 20, {"department_id": emergency.id})):
        await apply_event(db, actor, EventIn(id=uuid.uuid4(), type=type_, item_id=consumable.id,
                                             quantity=qty, occurred_at=datetime.now(UTC),
                                             **extra))
    other_events = await _snapshot(db, facility.id)
    report = await generate(db, seed=42, knobs=KNOBS, items_limit=5, **SHORT)

    # Act
    deleted = await reset_demo(db)

    # Assert
    assert deleted > 0
    assert await demo_facility(db) is None
    assert await db.get(Facility, report.facility_id) is None
    for model in (StockEvent, Batch, Item, Department, Supplier, User):
        left = await db.scalar(select(func.count()).select_from(model)
                               .where(model.facility_id == report.facility_id))
        assert left == 0, model.__name__
    assert await _snapshot(db, facility.id) == other_events


async def test_be_seed_reset_leaves_the_immutability_trigger_on(db, facility, admin, consumable):
    # Arrange
    await generate(db, seed=42, knobs=KNOBS, items_limit=3, **SHORT)
    await reset_demo(db)
    actor = Actor(user_id=admin.id, facility_id=facility.id, role="admin")
    result = await apply_event(db, actor, EventIn(
        id=uuid.uuid4(), type="STOCK_IN", item_id=consumable.id, quantity=5,
        occurred_at=datetime.now(UTC), batch_number="Z1", unit_cost_kobo=10))
    await db.commit()

    # Act / Assert
    with pytest.raises(DBAPIError):
        async with db.begin_nested():
            await db.execute(text("UPDATE stock_event SET quantity = 6 WHERE id = :id"),
                             {"id": result.events[0].id})


async def test_regression_reset_does_not_scan_stock_event_once_per_deleted_row(db):
    # Arrange: the self-referencing reverses_event_id foreign key has only a partial index,
    # so deleting N events ran N full scans of stock_event ("is anything reversing this
    # row?"); a 78k-event reset ran for minutes. About 4,000 events here.
    await generate(db, seed=42, knobs=KNOBS, items_limit=20,
                   start=date(2019, 1, 1), end=date(2019, 12, 31))
    list_indexes = text("SELECT indexname FROM pg_indexes WHERE tablename = 'stock_event'")
    indexes_before = set((await db.scalars(list_indexes)).all())

    # Act
    began = time.perf_counter()
    deleted = await reset_demo(db)
    elapsed = time.perf_counter() - began

    # Assert
    assert deleted > 3_000
    assert elapsed < 2.0, f"reset took {elapsed:.1f}s"
    assert set((await db.scalars(list_indexes)).all()) == indexes_before  # nothing left behind


async def test_be_seed_reset_without_demo_facility_is_a_no_op(db):
    # Act / Assert
    assert await reset_demo(db) == 0


async def test_be_seed_02_items_limit_and_range_are_respected(db):
    # Act
    report = await generate(db, seed=42, knobs=KNOBS, items_limit=10, **SHORT)

    # Assert
    items = await db.scalar(select(func.count()).select_from(Item)
                            .where(Item.facility_id == report.facility_id))
    first, last = (await db.execute(
        select(func.min(StockEvent.occurred_at), func.max(StockEvent.occurred_at))
        .where(StockEvent.facility_id == report.facility_id))).one()
    assert items == 10
    assert first >= datetime(2018, 12, 31, 23, 0, tzinfo=UTC)  # 2019-01-01 00:00 Lagos
    assert last < datetime(2019, 1, 20, 23, 0, tzinfo=UTC)


async def test_be_seed_02_uses_the_given_parameter_folder(db, tmp_path):
    # Arrange: the analyst's files dropped into another folder (here: the first 4 items)
    import shutil
    source = load_params()
    shutil.copy(source_dir() / "region_drivers.csv", tmp_path / "region_drivers.csv")
    lines = (source_dir() / "item_parameters.csv").read_text().splitlines()
    (tmp_path / "item_parameters.csv").write_text("\n".join(lines[:5]) + "\n")

    # Act
    report = await generate(db, seed=42, knobs=KNOBS, params=load_params(tmp_path), **SHORT)

    # Assert
    names = set((await db.scalars(select(Item.name)
                                  .where(Item.facility_id == report.facility_id))).all())
    assert names == {i.name for i in source.items[:4]}


def source_dir():
    from app.seed.params import DEFAULT_DIR
    return DEFAULT_DIR


async def test_regression_reset_covers_exactly_the_tables_that_hold_facility_rows(db):
    # Bug (found rebasing Phase 5 onto main): reset still deleted from email_outbox, which
    # the invite-links change dropped, so every --reset failed. The list must track the schema.
    # Arrange
    from sqlalchemy import text

    from app.seed.generator import _FACILITY_TABLES

    # Act
    rows = await db.execute(text(
        "SELECT c.table_name FROM information_schema.columns c "
        "JOIN information_schema.tables t USING (table_schema, table_name) "
        "WHERE c.column_name = 'facility_id' AND c.table_schema = 'public' "
        "AND t.table_type = 'BASE TABLE'"))
    facility_tables = {r[0] for r in rows} - {"stock_event"}  # deleted first, separately

    # Assert
    assert set(_FACILITY_TABLES) == facility_tables
