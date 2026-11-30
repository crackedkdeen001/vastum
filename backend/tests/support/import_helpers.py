"""Helpers for Phase 7 import tests: build CSV / xlsx files and drive the import API."""
import csv
import io

from openpyxl import Workbook

HEADER = ["Date", "Item", "Type", "Qty", "Batch", "Expiry", "Price", "Department", "To",
          "Supplier", "Reason", "Category", "Unit"]

# Mapping for files built with HEADER.
MAPPING = {"columns": {
    "occurred_at": "Date", "item_name": "Item", "event_type": "Type", "quantity": "Qty",
    "batch_number": "Batch", "expiry_date": "Expiry", "unit_cost": "Price",
    "department_name": "Department", "to_department_name": "To", "supplier_name": "Supplier",
    "waste_reason": "Reason", "category": "Category", "base_unit": "Unit"}}


def row(date="2024-03-05", item="Gloves", type_="Received", qty="100", batch="GL-1",
        expiry="2026-12-31", price="50", department="Pharmacy", to="", supplier="MedSupply",
        reason="", category="consumable", unit="pair") -> list[str]:
    return [date, item, type_, qty, batch, expiry, price, department, to, supplier, reason,
            category, unit]


def csv_bytes(rows, header=HEADER, delimiter=",", encoding="utf-8", title_rows=()) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=delimiter)
    for title in title_rows:
        writer.writerow(title)
    if header:
        writer.writerow(header)
    writer.writerows(rows)
    return buf.getvalue().encode(encoding)


def xlsx_bytes(rows, header=HEADER, title_rows=()) -> bytes:
    wb = Workbook()
    ws = wb.active
    for title in title_rows:
        ws.append(list(title))
    if header:
        ws.append(header)
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def upload(client, headers, data: bytes, name="stock.csv"):
    return await client.post("/api/v1/imports", files={"file": (name, data)}, headers=headers)


async def upload_ok(client, headers, data: bytes, name="stock.csv") -> dict:
    response = await upload(client, headers, data, name)
    assert response.status_code == 201, response.text
    return response.json()


async def preview(client, headers, job_id, mapping=MAPPING):
    return await client.post(f"/api/v1/imports/{job_id}/preview",
                             json={"column_mapping": mapping}, headers=headers)


async def preview_ok(client, headers, job_id, mapping=MAPPING) -> dict:
    response = await preview(client, headers, job_id, mapping)
    assert response.status_code == 200, response.text
    return response.json()


async def commit(client, headers, job_id):
    return await client.post(f"/api/v1/imports/{job_id}/commit", headers=headers)


async def import_file(client, headers, data: bytes, name="stock.csv", mapping=MAPPING) -> dict:
    """Upload, preview and commit; returns the commit report."""
    job = await upload_ok(client, headers, data, name)
    await preview_ok(client, headers, job["id"], mapping)
    response = await commit(client, headers, job["id"])
    assert response.status_code == 200, response.text
    return response.json()
