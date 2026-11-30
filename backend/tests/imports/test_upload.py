"""BE-API-28 / 30a: upload and fetch an import job."""
import hashlib

from sqlalchemy import select

from app.models.import_job import ImportJob
from tests.support.import_helpers import HEADER, csv_bytes, row, upload, upload_ok, xlsx_bytes


async def test_be_api_28_csv_upload_returns_columns_sample_and_suggestion(client, db,
                                                                         admin_headers, admin):
    # Arrange
    data = csv_bytes([row(item=f"Item {i}") for i in range(25)])

    # Act
    job = await upload_ok(client, admin_headers, data)

    # Assert
    assert (job["status"], job["file_name"], job["file_type"]) == ("PENDING", "stock.csv", "csv")
    assert job["columns"] == HEADER
    assert job["rows_total"] == 25
    assert len(job["sample_rows"]) == 20
    assert job["sample_rows"][0][:4] == ["2024-03-05", "Item 0", "Received", "100"]
    assert job["suggested_mapping"]["item_name"] == "Item"
    stored = await db.scalar(select(ImportJob).where(ImportJob.id == job["id"]))
    assert stored.file_hash == hashlib.sha256(data).hexdigest()
    assert stored.file_data == data
    assert stored.created_by == admin.id


async def test_be_api_28_xlsx_upload(client, admin_headers):
    # Arrange
    data = xlsx_bytes([row()])

    # Act
    job = await upload_ok(client, admin_headers, data, name="stock.xlsx")

    # Assert
    assert (job["file_type"], job["sheet_name"], job["rows_total"]) == ("xlsx", "Sheet", 1)


async def test_be_imp_01_file_over_5mb_is_413(client, admin_headers):
    # Arrange
    data = csv_bytes([row()]) + b"x" * (5 * 1024 * 1024)

    # Act
    response = await upload(client, admin_headers, data)

    # Assert
    assert response.status_code == 413
    assert response.json()["error"]["details"] == {"field": "file"}


async def test_be_imp_01_unreadable_file_is_422(client, admin_headers):
    # Arrange / Act
    response = await upload(client, admin_headers, b"%PDF-1.7 not a sheet", name="x.pdf")

    # Assert
    assert response.status_code == 422


async def test_be_api_28_only_admins_can_import(client, logger_headers, viewer_headers):
    # Arrange
    data = csv_bytes([row()])

    # Act
    responses = [await upload(client, h, data) for h in (logger_headers, viewer_headers)]

    # Assert
    assert [r.status_code for r in responses] == [403, 403]


async def test_be_api_30a_get_returns_job_without_the_file(client, admin_headers,
                                                           other_admin_headers):
    # Arrange
    job = await upload_ok(client, admin_headers, csv_bytes([row()]))

    # Act
    own = await client.get(f"/api/v1/imports/{job['id']}", headers=admin_headers)
    foreign = await client.get(f"/api/v1/imports/{job['id']}", headers=other_admin_headers)

    # Assert
    assert own.status_code == 200
    assert "file_data" not in own.json() and "sample_rows" not in own.json()
    assert foreign.status_code == 404
