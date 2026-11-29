"""BE-SYNC-02/03: GET /sync/pull."""
import base64

from app.models.catalogue import Department
from tests.support.ledger_helpers import ago, event, post_ok, stock_in
from tests.support.sync_helpers import ids, pull, pull_all, push_ok


async def test_be_sync_02_first_pull_has_catalogue_batches_and_90_days_of_events(
        client, admin_headers, drug, emergency, supplier):
    # Arrange
    old = await stock_in(client, admin_headers, drug, 50, "OLD", occurred_at=ago(days=100))
    recent = (await post_ok(client, admin_headers,
                            {**event("USAGE", drug, 2), "occurred_at": ago(days=10)}))[0]

    # Act
    pages, _ = await pull_all(client, admin_headers)

    # Assert
    assert ids(pages, "items") == [str(drug.id)]
    assert ids(pages, "departments") == [str(emergency.id)]
    assert ids(pages, "suppliers") == [str(supplier.id)]
    assert ids(pages, "batches") == [old["batch_id"]]
    assert ids(pages, "stock_events") == [recent["id"]]


async def test_be_sync_02_last_page_carries_snapshots(client, admin_headers, drug):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 10, cost=300)
    await post_ok(client, admin_headers, event("USAGE", drug, 4))

    # Act
    page = (await pull_all(client, admin_headers))[0][-1]

    # Assert
    assert page["stock_snapshot"] == [{
        "item_id": str(drug.id), "on_hand": 6, "value_kobo": 1_800,
        "earliest_expiry": page["stock_snapshot"][0]["earliest_expiry"]}]
    assert page["batch_snapshot"] == [
        {"batch_id": created["batch_id"], "item_id": str(drug.id), "on_hand": 6}]
    assert page["recommendations"] == []


async def test_be_sync_02_incremental_pull_returns_only_what_changed(client, admin_headers,
                                                                     drug, emergency):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    _, cursor = await pull_all(client, admin_headers)
    theatre = (await client.post("/api/v1/departments", json={"name": "Theatre"},
                                 headers=admin_headers)).json()
    await client.patch(f"/api/v1/items/{drug.id}", json={"reorder_level": 5},
                       headers=admin_headers)
    usage = (await post_ok(client, admin_headers, event("USAGE", drug, 1)))[0]

    # Act
    pages, _ = await pull_all(client, admin_headers, cursor)

    # Assert
    assert ids(pages, "departments") == [theatre["id"]]
    assert ids(pages, "items") == [str(drug.id)]
    assert pages[0]["items"][0]["reorder_level"] == 5
    assert ids(pages, "stock_events") == [usage["id"]]
    assert ids(pages, "batches") == []
    assert ids(pages, "suppliers") == []


async def test_be_sync_02_nothing_changed_returns_empty_lists_and_snapshots(client,
                                                                            admin_headers,
                                                                            drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 10)
    _, cursor = await pull_all(client, admin_headers)

    # Act
    pages, again = await pull_all(client, admin_headers, cursor)

    # Assert
    assert len(pages) == 1
    for key in ("items", "departments", "suppliers", "batches", "stock_events"):
        assert pages[0][key] == []
    assert pages[0]["stock_snapshot"][0]["on_hand"] == 10
    assert (await pull_all(client, admin_headers, again))[0][0]["items"] == []


async def test_be_sync_02_pages_hold_at_most_1000_rows(client, db, admin_headers, facility):
    # Arrange
    db.add_all([Department(facility_id=facility.id, name=f"Ward {i:04}") for i in range(1_050)])
    await db.flush()

    # Act
    pages, cursor = await pull_all(client, admin_headers)

    # Assert
    assert len(pages) == 2
    assert len(pages[0]["departments"]) == 1_000
    assert pages[0]["stock_snapshot"] is None  # snapshots only on the last page
    assert pages[1]["stock_snapshot"] is not None
    assert len(set(ids(pages, "departments"))) == 1_050
    assert (await pull_all(client, admin_headers, cursor))[0][0]["departments"] == []


async def test_be_sync_02_ninety_day_window_holds_across_first_pull_pages(client, db,
                                                                          admin_headers,
                                                                          facility, drug):
    # Arrange
    await stock_in(client, admin_headers, drug, 50, "OLD", occurred_at=ago(days=120))
    db.add_all([Department(facility_id=facility.id, name=f"Ward {i:04}") for i in range(1_005)])
    await db.flush()

    # Act
    pages, _ = await pull_all(client, admin_headers)

    # Assert
    assert len(pages) == 2
    assert ids(pages, "stock_events") == []


async def test_be_sync_03_own_rejected_events_come_back_with_reason(client, admin_headers, drug):
    # Arrange
    _, cursor = await pull_all(client, admin_headers)
    rejected = event("USAGE", drug, 7)  # nothing in stock
    await push_ok(client, admin_headers, [rejected])

    # Act
    pages, _ = await pull_all(client, admin_headers, cursor)

    # Assert
    stored = pages[0]["stock_events"]
    assert [(e["id"], e["status"], e["reject_reason"]) for e in stored] == [
        (rejected["id"], "REJECTED", "INSUFFICIENT_STOCK")]


async def test_be0_tenancy_pull_only_returns_own_facility(client, admin_headers,
                                                          other_admin_headers, other_item, drug):
    # Arrange / Act
    pages, _ = await pull_all(client, other_admin_headers)

    # Assert
    assert ids(pages, "items") == [str(other_item.id)]


async def test_be_sync_02_tampered_cursor_is_422(client, admin_headers):
    # Arrange
    forged = base64.urlsafe_b64encode(b'{"v": 1, "ps": "1:2:3; DROP"}').decode()

    # Act
    responses = [await client.get(f"/api/v1/sync/pull?since={c}", headers=admin_headers)
                 for c in ("garbage", forged)]

    # Assert
    assert [r.status_code for r in responses] == [422, 422]


async def test_be_sync_02_viewer_can_pull(client, viewer_headers, drug):
    # Arrange / Act
    page = await pull(client, viewer_headers)

    # Assert
    assert ids([page], "items") == [str(drug.id)]


async def test_be_sync_02_pulled_events_match_the_event_api_shape(client, admin_headers, drug):
    # Arrange
    created = await stock_in(client, admin_headers, drug, 3)

    # Act
    pulled = (await pull_all(client, admin_headers))[0][0]["stock_events"][0]

    # Assert
    assert pulled == created
