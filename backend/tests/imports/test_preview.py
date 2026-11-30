"""BE-API-29: exact dry run of every row, rolled back."""
from sqlalchemy import func, select

from app.models.catalogue import Department, Item, Supplier
from app.models.event import StockEvent
from tests.support.import_helpers import (
    csv_bytes,
    import_file,
    preview,
    preview_ok,
    row,
    upload_ok,
    xlsx_bytes,
)


async def _count(db, model) -> int:
    return await db.scalar(select(func.count()).select_from(model))


async def test_be_api_29_preview_totals_results_and_will_create(client, db, admin_headers):
    # Arrange
    data = csv_bytes([
        row(),                                                    # stock in 100 gloves
        row(type_="Issued", qty="30", department="Emergency"),    # valid usage
        row(type_="Issued", qty="500"),                           # more than on hand
        row(qty="lots"),                                          # unreadable quantity
    ])
    job = await upload_ok(client, admin_headers, data)

    # Act
    result = await preview_ok(client, admin_headers, job["id"])

    # Assert
    assert result["totals"] == {"rows_total": 4, "valid": 2, "invalid": 2, "duplicate": 0,
                                "warned": 0}
    assert [(r["row"], r["status"], r["code"]) for r in result["rows"]] == [
        (2, "VALID", None), (3, "VALID", None),
        (4, "INVALID", "INSUFFICIENT_STOCK"), (5, "INVALID", "VALIDATION_ERROR")]
    assert result["will_create"] == {"items": ["Gloves"], "departments": ["Emergency",
                                                                          "Pharmacy"],
                                     "suppliers": ["MedSupply"]}
    assert result["status"] == "PREVIEWED"


async def test_be_api_29_preview_writes_nothing(client, db, admin_headers):
    # Arrange
    job = await upload_ok(client, admin_headers, csv_bytes([row(), row(type_="Issued")]))
    before = [await _count(db, m) for m in (Item, Department, Supplier, StockEvent)]

    # Act
    await preview_ok(client, admin_headers, job["id"])

    # Assert
    assert [await _count(db, m) for m in (Item, Department, Supplier, StockEvent)] == before


async def test_be_api_29_existing_names_are_matched_not_created(client, admin_headers, consumable,
                                                                pharmacy):
    # Arrange: "gloves (m)" matches the existing "Gloves (M)" item case-insensitively
    job = await upload_ok(client, admin_headers,
                          csv_bytes([row(item="gloves (m)", department="PHARMACY")]))

    # Act
    result = await preview_ok(client, admin_headers, job["id"])

    # Assert
    assert result["will_create"]["items"] == []
    assert result["will_create"]["departments"] == []


async def test_be_imp_05_same_day_usage_listed_before_delivery_is_valid(client, admin_headers):
    # Arrange
    job = await upload_ok(client, admin_headers, csv_bytes([
        row(type_="Issued", qty="40"), row(type_="Received", qty="100")]))

    # Act
    result = await preview_ok(client, admin_headers, job["id"])

    # Assert
    assert result["totals"]["valid"] == 2


async def test_be_api_29_only_first_50_rows_are_listed(client, admin_headers):
    # Arrange
    job = await upload_ok(client, admin_headers,
                          csv_bytes([row(batch=f"B{i}") for i in range(60)]))

    # Act
    result = await preview_ok(client, admin_headers, job["id"])

    # Assert
    assert result["totals"]["valid"] == 60
    assert len(result["rows"]) == 50


async def test_be_api_29_numeric_batch_warning_is_counted(client, admin_headers):
    # Arrange
    job = await upload_ok(client, admin_headers, xlsx_bytes([row(batch=123)]), name="s.xlsx")

    # Act
    result = await preview_ok(client, admin_headers, job["id"])

    # Assert
    assert result["totals"]["warned"] == 1
    assert result["rows"][0]["warnings"][0]["code"] == "BATCH_NUMBER_NUMERIC"


async def test_be_imp_06_preview_of_an_already_imported_file_shows_duplicates(client,
                                                                               admin_headers):
    # Arrange
    data = csv_bytes([row(), row(type_="Issued")])
    await import_file(client, admin_headers, data)
    again = await upload_ok(client, admin_headers, data)

    # Act
    result = await preview_ok(client, admin_headers, again["id"])

    # Assert
    assert result["totals"]["duplicate"] == 2
    assert result["totals"]["valid"] == 0


async def test_be_api_29_bad_mapping_is_import_mapping_invalid(client, admin_headers):
    # Arrange
    job = await upload_ok(client, admin_headers, csv_bytes([row()]))

    # Act
    response = await preview(client, admin_headers, job["id"], {"columns": {"item_name": "Item"}})

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "IMPORT_MAPPING_INVALID"
