"""BE-SEED-05 / DA-SYN-10: the three planted stories, checked on the stored ledger.

One generation (2019-2022, 15 items, calibrated) is shared by the module: it runs on its own
connection inside a transaction that is rolled back at the end.
"""
from datetime import date

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.seed.generator import generate
from app.seed.params import load_params
from app.seed.validation import check_stories, negative_batches

pytestmark = pytest.mark.asyncio(loop_scope="module")


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def seeded(migrated_test_db):
    engine = create_async_engine(migrated_test_db, poolclass=NullPool,
                                 connect_args={"options": "-c timezone=UTC"})
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(bind=conn, join_transaction_mode="create_savepoint",
                               expire_on_commit=False)
        report = await generate(session, seed=42, items_limit=15,
                                start=date(2019, 1, 1), end=date(2022, 12, 31))
        stories = {s.name: s for s in await check_stories(session, report.facility_id,
                                                          load_params())}
        yield session, report, stories
        await session.close()
        await trans.rollback()
    await engine.dispose()


async def test_be_seed_05_acute_pandemic_respiratory_stockouts(seeded):
    # Arrange
    _, _, stories = seeded

    # Act
    story = stories["acute_respiratory_stockouts"]

    # Assert: clearly more respiratory stockout days per week in Acute than before it
    assert story.passed, story.detail
    assert story.numbers["acute_days"] >= 10
    assert story.numbers["acute_per_week"] >= 2 * story.numbers["pre_per_week"]


async def test_be_seed_05_recovery_expiry_pile_up_from_panic_buying(seeded):
    # Arrange
    _, _, stories = seeded

    # Act
    story = stories["recovery_expiry_pile_up"]

    # Assert: Recovery is the worst phase for respiratory/ICU expiry, and panic stock is in it
    assert story.passed, story.detail
    assert story.numbers["recovery_per_quarter"] >= 1.4 * story.numbers["pre_per_quarter"]
    assert story.numbers["recovery_per_quarter"] > story.numbers["acute_per_quarter"]
    assert story.numbers["recovery_panic_value"] > 0


async def test_be_seed_05_theatre_surge_as_backlog_clears(seeded):
    # Arrange
    _, _, stories = seeded

    # Act
    story = stories["theatre_surge"]

    # Assert: theatre usage dips in Acute and surges above Pre-Pandemic in Recovery
    assert story.passed, story.detail
    assert story.numbers["recovery_per_week"] >= 1.2 * story.numbers["pre_per_week"]
    assert story.numbers["acute_per_week"] < story.numbers["pre_per_week"]


async def test_be_seed_03_story_ledger_has_no_negative_batches_or_mismatches(seeded):
    # Arrange
    session, report, _ = seeded

    # Act
    negatives = await negative_batches(session, report.facility_id)

    # Assert
    assert report.mismatches == []
    assert negatives == 0


@pytest.mark.parametrize("name", ["acute_respiratory_stockouts", "recovery_expiry_pile_up",
                                  "theatre_surge"])
async def test_be_seed_05_story_reports_carry_numbers_for_the_summary(seeded, name):
    # Arrange
    _, _, stories = seeded

    # Act
    story = stories[name]

    # Assert
    assert story.detail and story.numbers
