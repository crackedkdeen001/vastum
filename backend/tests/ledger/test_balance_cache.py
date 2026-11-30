"""The import balance cache must give exactly the same results as the database path."""
import uuid
from datetime import UTC, datetime, timedelta

from app.schemas.events import EventIn
from app.services.ledger import Actor, BalanceCache, apply_event

T0 = datetime(2024, 1, 1, tzinfo=UTC)


def _events(item, dept) -> list[dict]:
    """Deliveries, FEFO splits, a count, waste, a transfer, a late usage that causes a
    conflict, an expired batch, and an over-draw that is rejected."""
    day = lambda d: T0 + timedelta(days=d)
    return [
        {"type": "STOCK_IN", "quantity": 10, "occurred_at": day(0), "batch_number": "A",
             "expiry_date": (T0 + timedelta(days=40)).date(), "unit_cost_kobo": 100},
        {"type": "STOCK_IN", "quantity": 8, "occurred_at": day(1), "batch_number": "B",
             "expiry_date": (T0 + timedelta(days=400)).date(), "unit_cost_kobo": 120},
        {"type": "USAGE", "quantity": 12, "occurred_at": day(5)},               # splits A then B
        {"type": "COUNT_ADJUST", "quantity": 5, "occurred_at": day(6)},         # item-level count
        {"type": "WASTE", "quantity": 1, "occurred_at": day(7), "waste_reason": "DAMAGED"},
        {"type": "TRANSFER", "quantity": 2, "occurred_at": day(8), "department_id": dept.id,
             "to_department_id": None},
        {"type": "USAGE", "quantity": 3, "occurred_at": day(3)},                # late: conflict
        {"type": "USAGE", "quantity": 50, "occurred_at": day(9)},               # rejected
        {"type": "STOCK_IN", "quantity": 4, "occurred_at": day(60), "batch_number": "A"},  # reuse A
        {"type": "USAGE", "quantity": 2, "occurred_at": day(61)},               # A expired: skip it
        {"type": "WASTE", "quantity": 1, "occurred_at": day(62), "waste_reason": "EXPIRED"},
    ]


async def _run(db, admin, item, dept, other_dept, cache):
    actor = Actor(admin.id, admin.facility_id, admin.role)
    out = []
    for i, spec in enumerate(_events(item, dept)):
        if spec["type"] == "TRANSFER":
            spec = {**spec, "to_department_id": other_dept.id}
        data = EventIn(id=uuid.uuid5(uuid.NAMESPACE_OID, f"cache-{i}"), item_id=item.id, **spec)
        result = await apply_event(db, actor, data, balance_cache=cache)
        out.append([(e.status, e.reject_reason, e.quantity, e.delta_sign, e.warnings,
                     str(e.batch_id) is not None) for e in result.events])
    return out


async def test_balance_cache_matches_database_path(db, admin, drug, emergency, pharmacy):
    # Arrange
    savepoint = await db.begin_nested()
    without = await _run(db, admin, drug, emergency, pharmacy, cache=None)
    await savepoint.rollback()

    # Act
    with_cache = await _run(db, admin, drug, emergency, pharmacy, cache=BalanceCache())

    # Assert
    assert with_cache == without
    statuses = [part[0] for row in with_cache for part in row]
    assert "REJECTED" in statuses and statuses.count("ACCEPTED") > 5
