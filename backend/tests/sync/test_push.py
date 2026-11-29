"""BE-SYNC-01/03/05/07, BE-AC-04, BE-AUTH-04: POST /sync/push."""
import uuid

from sqlalchemy import func, select

from app.models.event import StockEvent
from tests.support.ledger_helpers import ago, event, item_on_hand, stock_in
from tests.support.sync_helpers import DEVICE, push, push_ok


async def _count(db) -> int:
    return await db.scalar(select(func.count()).select_from(StockEvent))


async def test_be_sync_01_results_in_input_order_applied_by_occurred_at(client, admin_headers,
                                                                         drug):
    # Arrange: the usage is listed first but happened after the stock-in
    usage = {**event("USAGE", drug, 3), "occurred_at": ago(hours=1)}
    stock = {**event("STOCK_IN", drug, 5, batch_number="B", unit_cost_kobo=10,
                     expiry_date="2030-01-01"), "occurred_at": ago(hours=2)}

    # Act
    results = await push_ok(client, admin_headers, [usage, stock])

    # Assert
    assert [r["id"] for r in results] == [usage["id"], stock["id"]]
    assert [r["status"] for r in results] == ["ACCEPTED", "ACCEPTED"]
    assert await item_on_hand(client, admin_headers, drug) == 2


async def test_be_ac_04_push_of_200_with_3_invalid_accepts_197(client, admin_headers, drug):
    # Arrange
    stock = {**event("STOCK_IN", drug, 1_000, batch_number="BIG", unit_cost_kobo=10,
                     expiry_date="2030-01-01"), "occurred_at": ago(hours=5)}
    usages = [{**event("USAGE", drug, 1), "occurred_at": ago(minutes=200 - i)}
              for i in range(196)]
    invalid = [
        {**event("USAGE", drug, 0), "occurred_at": ago(minutes=2)},       # quantity <= 0
        {**event("WASTE", drug, 1), "occurred_at": ago(minutes=2)},       # no reason
        {**event("USAGE", drug, 50_000), "occurred_at": ago(minutes=1)},  # more than on hand
    ]
    batch = [stock, *usages, *invalid]
    assert len(batch) == 200

    # Act
    results = await push_ok(client, admin_headers, batch)

    # Assert
    accepted = [r for r in results if r["status"] == "ACCEPTED"]
    rejected = [r for r in results if r["status"] == "REJECTED"]
    assert len(accepted) == 197
    assert [r["reject_reason"] for r in rejected] == [
        "VALIDATION_ERROR", "REASON_REQUIRED", "INSUFFICIENT_STOCK"]


async def test_be_sync_01_malformed_event_does_not_block_the_rest(client, db, admin_headers,
                                                                  drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    bad = {**event("USAGE", drug, 1), "type": "BORROW"}
    good = event("USAGE", drug, 2)

    # Act
    results = await push_ok(client, admin_headers, [bad, good])

    # Assert
    assert results[0] == {"id": bad["id"], "status": "REJECTED",
                          "reject_reason": "VALIDATION_ERROR"}
    assert results[1]["status"] == "ACCEPTED"
    assert await db.get(StockEvent, uuid.UUID(bad["id"])) is None


async def test_be_sync_01_event_with_unreadable_id_reports_null_id(client, admin_headers, drug):
    # Arrange
    bad = {**event("USAGE", drug, 1), "id": "not-a-uuid"}

    # Act
    results = await push_ok(client, admin_headers, [bad])

    # Assert
    assert results == [{"id": None, "status": "REJECTED", "reject_reason": "VALIDATION_ERROR"}]


async def test_be_sync_03_repush_returns_stored_results_and_creates_nothing(client, db,
                                                                            admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 3)
    batch = [event("USAGE", drug, 2), event("USAGE", drug, 5)]
    first = await push_ok(client, admin_headers, batch)
    before = await _count(db)

    # Act
    second = await push_ok(client, admin_headers, batch)

    # Assert
    assert second == first
    assert await _count(db) == before
    assert await item_on_hand(client, admin_headers, drug) == 1


async def test_be_sync_01_device_id_is_stamped_when_event_has_none(client, db, admin_headers,
                                                                   drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 5)
    plain = event("USAGE", drug, 1)
    own = event("USAGE", drug, 1, client_device_id="phone-9")

    # Act
    await push_ok(client, admin_headers, [plain, own])

    # Assert
    stored = {str(e.id): e.client_device_id for e in await db.scalars(
        select(StockEvent).where(StockEvent.id.in_([uuid.UUID(plain["id"]),
                                                   uuid.UUID(own["id"])])))}
    assert stored == {plain["id"]: DEVICE, own["id"]: "phone-9"}


async def test_be_auth_04_events_are_recorded_against_the_pushing_user(client, db, admin_headers,
                                                                       logger_headers,
                                                                       logger_user, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 5)
    usage = event("USAGE", drug, 1)

    # Act
    await push_ok(client, logger_headers, [usage])

    # Assert
    stored = await db.get(StockEvent, uuid.UUID(usage["id"]))
    assert stored.user_id == logger_user.id


async def test_be_auth_04_deactivated_user_cannot_push(client, db, logger_user, logger_headers,
                                                       drug):
    # Arrange
    logger_user.is_active = False
    await db.flush()

    # Act
    response = await push(client, logger_headers, [event("USAGE", drug, 1)])

    # Assert
    assert response.status_code == 401


async def test_be_sync_01_unknown_item_is_reported_and_not_stored(client, admin_headers):
    # Arrange
    ghost = {"id": str(uuid.uuid4()), "type": "USAGE", "item_id": str(uuid.uuid4()),
             "quantity": 1, "occurred_at": ago(minutes=1)}

    # Act
    results = await push_ok(client, admin_headers, [ghost])

    # Assert
    assert results == [{"id": ghost["id"], "status": "REJECTED",
                        "reject_reason": "INVALID_REFERENCE"}]


async def test_be_sync_01_viewer_cannot_push(client, viewer_headers, drug):
    # Arrange / Act
    response = await push(client, viewer_headers, [event("USAGE", drug, 1)])

    # Assert
    assert response.status_code == 403


async def test_be_sync_01_more_than_200_events_is_422(client, admin_headers, drug):
    # Arrange / Act
    response = await push(client, admin_headers, [event("USAGE", drug, 1) for _ in range(201)])

    # Assert
    assert response.status_code == 422


async def test_be_sync_01_device_id_is_required(client, admin_headers, drug):
    # Arrange / Act
    response = await client.post("/api/v1/sync/push", json={"events": []},
                                 headers=admin_headers)

    # Assert
    assert response.status_code == 422


async def test_be_sync_01_response_has_no_server_cursor(client, admin_headers, drug):
    # Arrange / Act
    response = await push(client, admin_headers, [])

    # Assert
    assert response.json() == {"results": []}


async def test_be_api_11_bulk_validates_each_event_on_its_own(client, admin_headers, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 5)
    bad = {**event("WASTE", drug, 1), "waste_reason": "STOLEN"}
    good = event("USAGE", drug, 1)

    # Act
    response = await client.post("/api/v1/events/bulk", json={"events": [bad, good]},
                                 headers=admin_headers)

    # Assert
    assert response.status_code == 200
    assert [r["status"] for r in response.json()["results"]] == ["REJECTED", "ACCEPTED"]
