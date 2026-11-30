"""BE-API-30, BE-IMP-03/05/06, BE-AC-08: committing an import."""
import uuid

import pytest
from sqlalchemy import select

from app.models.catalogue import Department, Item, Supplier
from app.models.event import StockEvent
from app.models.import_job import ImportJob
from app.services.imports import runner
from tests.support.import_helpers import (
    commit,
    csv_bytes,
    import_file,
    preview_ok,
    row,
    upload_ok,
    xlsx_bytes,
)
from tests.support.ledger_helpers import item_on_hand


async def _events(db) -> list[StockEvent]:
    return list(await db.scalars(select(StockEvent).order_by(StockEvent.sync_seq)))


async def test_be_api_30_commit_creates_catalogue_and_events(client, db, admin, admin_headers,
                                                             facility):
    # Arrange
    data = csv_bytes([
        row(item="Ceftriaxone 1 g", category="drug", unit="vial", qty="10", batch="CF-1",
            price="2,500"),
        row(item="Ceftriaxone 1 g", type_="Issued", qty="4", department="Emergency",
            category="", unit=""),
        row(item="Mystery Box", category="", unit="", batch="MB-1", expiry=""),
    ])

    # Act
    report = await import_file(client, admin_headers, data, name="pharmacy-march.csv")

    # Assert
    assert (report["status"], report["rows_imported"], report["rows_rejected"]) == (
        "COMPLETED", 3, 0)
    items = {i.name: i for i in await db.scalars(select(Item))}
    assert (items["Ceftriaxone 1 g"].category, items["Ceftriaxone 1 g"].base_unit) == (
        "drug", "vial")
    assert (items["Mystery Box"].category, items["Mystery Box"].base_unit) == ("other", "unit")
    assert {d.name for d in await db.scalars(select(Department))} == {"Pharmacy", "Emergency"}
    assert [s.name for s in await db.scalars(select(Supplier))] == ["MedSupply"]
    events = await _events(db)
    assert all(e.source == "IMPORT" and e.user_id == admin.id for e in events)
    assert events[0].note == "Imported from pharmacy-march.csv, row 2"
    item = items["Ceftriaxone 1 g"]
    assert await item_on_hand(client, admin_headers, item) == 6


async def test_be_imp_04_rejected_rows_are_reported_with_row_and_values(client, admin_headers):
    # Arrange
    data = csv_bytes([row(), row(type_="Issued", qty="999"), row(qty="lots")])

    # Act
    report = await import_file(client, admin_headers, data)

    # Assert
    assert (report["rows_imported"], report["rows_rejected"]) == (1, 2)
    assert [(e["row"], e["code"]) for e in report["errors"]] == [
        (3, "INSUFFICIENT_STOCK"), (4, "VALIDATION_ERROR")]
    assert report["errors"][1]["values"]["Qty"] == "lots"
    assert report["errors"][0]["message"]


async def test_be_imp_05_events_are_applied_oldest_first(client, db, admin_headers):
    # Arrange: usage listed first but dated after the delivery
    data = csv_bytes([row(date="2024-03-06", type_="Issued", qty="5"),
                      row(date="2024-03-01", qty="20")])

    # Act
    report = await import_file(client, admin_headers, data)

    # Assert
    assert report["rows_imported"] == 2
    assert [e.type for e in await _events(db)] == ["STOCK_IN", "USAGE"]


async def test_be_imp_02_transfer_rows_are_imported(client, db, admin_headers):
    # Arrange
    data = csv_bytes([row(qty="50"), row(type_="Transferred", qty="20", to="Emergency")])

    # Act
    report = await import_file(client, admin_headers, data)

    # Assert
    assert report["rows_imported"] == 2
    transfer = (await _events(db))[-1]
    departments = {d.id: d.name for d in await db.scalars(select(Department))}
    assert (transfer.type, departments[transfer.department_id],
            departments[transfer.to_department_id]) == ("TRANSFER", "Pharmacy", "Emergency")


async def test_be_api_30_commit_requires_a_preview(client, admin_headers):
    # Arrange
    job = await upload_ok(client, admin_headers, csv_bytes([row()]))

    # Act
    response = await commit(client, admin_headers, job["id"])

    # Assert
    assert response.status_code == 409


async def test_be_api_30_committing_twice_returns_the_same_report(client, db, admin_headers):
    # Arrange
    job = await upload_ok(client, admin_headers, csv_bytes([row()]))
    await preview_ok(client, admin_headers, job["id"])
    first = (await commit(client, admin_headers, job["id"])).json()
    count = len(await _events(db))

    # Act
    second = await commit(client, admin_headers, job["id"])

    # Assert
    assert second.status_code == 200
    assert second.json() == first
    assert len(await _events(db)) == count


async def test_be_ac_08_importing_the_same_file_twice_imports_its_rows_once(client, db,
                                                                            admin_headers):
    # Arrange
    data = csv_bytes([row(), row(type_="Issued", qty="10"), row(type_="Issued", qty="5")])
    first = await import_file(client, admin_headers, data)
    count = len(await _events(db))

    # Act
    second = await import_file(client, admin_headers, data)

    # Assert
    assert first["rows_imported"] == 3
    assert (second["rows_imported"], second["rows_duplicate"]) == (0, 3)
    assert len(await _events(db)) == count


async def test_be_imp_06_same_file_at_two_facilities_does_not_collide(client, admin_headers,
                                                                      other_admin_headers):
    # Arrange
    data = csv_bytes([row()])
    await import_file(client, admin_headers, data)

    # Act
    report = await import_file(client, other_admin_headers, data)

    # Assert
    assert (report["rows_imported"], report["rows_duplicate"]) == (1, 0)


async def test_be_imp_04_numeric_batch_warning_is_in_the_report(client, admin_headers):
    # Arrange
    data = xlsx_bytes([row(batch=123)])

    # Act
    report = await import_file(client, admin_headers, data, name="stock.xlsx")

    # Assert
    assert (report["rows_imported"], report["rows_warned"]) == (1, 1)
    assert report["warnings"][0]["code"] == "BATCH_NUMBER_NUMERIC"
    assert report["warnings"][0]["row"] == 2


async def test_be_dm_08_file_is_cleared_once_completed(client, db, admin_headers):
    # Arrange / Act
    report = await import_file(client, admin_headers, csv_bytes([row()]))

    # Assert
    job = await db.get(ImportJob, uuid.UUID(report["id"]), populate_existing=True)
    assert job.file_data is None
    assert job.completed_at is not None


async def test_be0_tenancy_other_facility_cannot_touch_the_job(client, admin_headers,
                                                               other_admin_headers):
    # Arrange
    job = await upload_ok(client, admin_headers, csv_bytes([row()]))

    # Act
    responses = [
        await client.post(f"/api/v1/imports/{job['id']}/preview",
                          json={"column_mapping": {}}, headers=other_admin_headers),
        await commit(client, other_admin_headers, job["id"]),
    ]

    # Assert
    assert [r.status_code for r in responses] == [404, 404]


async def test_be_imp_05_failed_commit_can_be_retried(client, db, admin_headers, monkeypatch):
    # Arrange: the third row blows up once, mid-commit
    data = csv_bytes([row(batch="B1"), row(batch="B2"), row(batch="B3")])
    job = await upload_ok(client, admin_headers, data)
    await preview_ok(client, admin_headers, job["id"])
    real_apply = runner.apply_event
    calls = {"n": 0}

    async def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("database went away")
        return await real_apply(*args, **kwargs)

    monkeypatch.setattr(runner, "apply_event", flaky)
    failed = (await commit(client, admin_headers, job["id"])).json()

    # Act
    retried = (await commit(client, admin_headers, job["id"])).json()

    # Assert
    assert failed["status"] == "FAILED"
    assert retried["status"] == "COMPLETED"
    assert len(await _events(db)) == 3
    assert retried["rows_imported"] + retried["rows_duplicate"] == 3


@pytest.mark.parametrize("who", ["logger", "viewer"])
async def test_be_api_30_only_admins_commit(client, admin_headers, logger_headers,
                                            viewer_headers, who):
    # Arrange
    job = await upload_ok(client, admin_headers, csv_bytes([row()]))
    headers = {"logger": logger_headers, "viewer": viewer_headers}[who]

    # Act
    response = await commit(client, headers, job["id"])

    # Assert
    assert response.status_code == 403


async def test_regression_expired_only_stock_is_explained(client, admin_headers):
    # Gap: when only expired stock was left, the message said "Not enough ... in stock",
    # which is confusing when the shelf still has (expired) units.
    # Arrange
    data = csv_bytes([
        row(date="2024-03-01", item="Insulin", category="drug", unit="vial", qty="10",
            batch="IN-1", expiry="2024-03-10"),
        row(date="2024-03-05", item="Insulin", type_="Issued", qty="4", category="",
            unit=""),
        row(date="2024-03-15", item="Insulin", type_="Issued", qty="3", category="",
            unit=""),
    ])

    # Act
    report = await import_file(client, admin_headers, data)

    # Assert
    assert report["rows_imported"] == 2
    error = report["errors"][0]
    assert (error["row"], error["code"]) == (4, "INSUFFICIENT_STOCK")
    assert "expired" in error["message"]
    assert "6" in error["message"]                    # 6 expired vials left
    assert "EXPIRED" in error["message"]              # tells them how to fix it


async def test_regression_plain_shortfall_message_is_unchanged(client, admin_headers):
    # Arrange
    data = csv_bytes([row(qty="10"), row(type_="Issued", qty="50")])

    # Act
    report = await import_file(client, admin_headers, data)

    # Assert
    assert report["errors"][0]["message"].startswith("Not enough Gloves in stock on")


async def test_regression_runner_source_is_not_overwritten_when_creating_items(db, admin):
    # Bug (found building Phase 8): a loop variable named `source` in run_import shadowed the
    # `source` parameter, so any run that created a new item stored a row object as the
    # event source. File imports used the default and hid it; DB_SYNC runs crashed.
    # Arrange
    from app.services.imports.mapping import ColumnMapping, validate_mapping
    from app.services.imports.reader import read_file
    from app.services.imports.runner import run_import
    from app.services.ledger import Actor
    from tests.support.import_helpers import MAPPING
    parsed = read_file("s.csv", csv_bytes([row(item="Brand New Item")]))
    mapping = validate_mapping(ColumnMapping.model_validate(MAPPING), parsed.columns)

    # Act
    result = await run_import(db, actor=Actor(admin.id, admin.facility_id, "admin"),
                              file_name="s.csv", file_hash="h", parsed=parsed, mapping=mapping,
                              dry_run=False, source="DB_SYNC")

    # Assert
    assert result.count("VALID") == 1
    assert [e.source for e in await _events(db)] == ["DB_SYNC"]
