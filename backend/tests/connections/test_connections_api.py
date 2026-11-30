"""BE-API-32/33/34 and BE-AC-09: test, preview, create, list and patch connections."""
import uuid

from app.models.connection import DbConnection
from tests.support.connection_helpers import create_connection, create_ok
from tests.support.source_db import RO_PASSWORD, RW_PASSWORD, RW_USER, new_table


async def test_be_api_32_read_only_account_tests_ok(client, admin_headers, creds, source_table):
    # Arrange / Act
    response = await client.post("/api/v1/connections/test", json=creds(),
                                 headers=admin_headers)

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert (body["ok"], body["read_only"]) == (True, True)
    assert source_table.name in body["tables"]


async def test_be_ac_09_read_write_account_is_refused(client, admin_headers, creds, source_table):
    # Arrange / Act
    response = await client.post("/api/v1/connections/test",
                                 json=creds(RW_USER, RW_PASSWORD), headers=admin_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "NOT_READ_ONLY"


async def test_be_api_32_wrong_password_is_connection_failed(client, admin_headers, creds,
                                                             source_roles):
    # Arrange / Act
    response = await client.post("/api/v1/connections/test",
                                 json=creds(user="no_such_role", password="nope-nope"),
                                 headers=admin_headers)

    # Assert
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "CONNECTION_FAILED"


async def test_be_api_33_preview_shows_columns_rows_key_and_suggestion(client, admin_headers,
                                                                       creds, source_table):
    # Arrange
    import datetime as dt
    source_table.insert(*[{"id": i, "txn_date": dt.date(2026, 9, 1), "item": "Gloves",
                           "txn_type": "Received", "qty": 5} for i in range(1, 30)])

    # Act
    response = await client.post("/api/v1/connections/preview",
                                 json={**creds(), "source_table": source_table.name},
                                 headers=admin_headers)

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert body["columns"][:4] == ["id", "updated_at", "txn_date", "item"]
    assert len(body["rows"]) == 20 and body["rows"][0]["item"] == "Gloves"
    assert body["primary_key"] == ["id"]
    assert body["suggested_mapping"]["item_name"] == "item"
    assert body["suggested_mapping"]["quantity"] == "qty"


async def test_be_api_34_create_hides_and_encrypts_the_password(client, db, admin_headers, creds,
                                                                source_table):
    # Arrange / Act
    response = await create_connection(client, admin_headers, creds, source_table)

    # Assert
    assert response.status_code == 201
    body = response.json()
    assert "password" not in body and RO_PASSWORD not in response.text
    assert (body["status"], body["key_columns"], body["cursor_column"],
            body["sync_interval_minutes"]) == ("ACTIVE", ["id"], "updated_at", 360)
    row = await db.get(DbConnection, uuid.UUID(body["id"]))
    assert RO_PASSWORD not in row.password_encrypted


async def test_be_api_34_bad_mapping_interval_cursor_or_writer_are_refused(client, admin_headers,
                                                                          creds, source_table):
    # Arrange / Act
    bad_mapping = await create_connection(client, admin_headers, creds, source_table,
                                          column_mapping={"columns": {"item_name": "item"}})
    short = await create_connection(client, admin_headers, creds, source_table,
                                    sync_interval_minutes=30)
    cursor = await create_connection(client, admin_headers, creds, source_table,
                                     cursor_column="nope")
    writer = await create_connection(client, admin_headers, lambda: creds(RW_USER, RW_PASSWORD),
                                     source_table)

    # Assert
    assert bad_mapping.json()["error"]["code"] == "IMPORT_MAPPING_INVALID"
    assert short.status_code == 422
    assert cursor.json()["error"]["details"]["field"] == "cursor_column"
    assert writer.json()["error"]["code"] == "NOT_READ_ONLY"


async def test_be_imp_11_table_without_primary_key_needs_key_columns(client, admin_headers,
                                                                     creds, source_roles):
    # Arrange
    table = new_table(primary_key=False)
    table.create()
    try:
        # Act
        missing = await create_connection(client, admin_headers, creds, table)
        given = await create_connection(client, admin_headers, creds, table,
                                        key_columns=["id"])
    finally:
        table.drop()

    # Assert
    assert missing.status_code == 422
    assert missing.json()["error"]["details"]["field"] == "key_columns"
    assert given.status_code == 201 and given.json()["key_columns"] == ["id"]


async def test_be_api_34_list_and_patch(client, admin_headers, creds, source_table):
    # Arrange
    created = await create_ok(client, admin_headers, creds, source_table)
    url = f"/api/v1/connections/{created['id']}"

    # Act
    paused = await client.patch(url, json={"status": "PAUSED", "sync_interval_minutes": 120},
                                headers=admin_headers)
    bad_password = await client.patch(url, json={"username": "no_such_role",
                                                 "password": "wrong-one"}, headers=admin_headers)
    listed = await client.get("/api/v1/connections", headers=admin_headers)

    # Assert
    assert (paused.json()["status"], paused.json()["sync_interval_minutes"]) == ("PAUSED", 120)
    assert bad_password.json()["error"]["code"] == "CONNECTION_FAILED"
    assert [c["id"] for c in listed.json()["data"]] == [created["id"]]


async def test_be_api_34_password_rotation_is_retested_then_saved(client, db, admin_headers,
                                                                  creds, source_table):
    # Arrange
    created = await create_ok(client, admin_headers, creds, source_table)
    before = (await db.get(DbConnection, uuid.UUID(created["id"]))).password_encrypted

    # Act
    response = await client.patch(f"/api/v1/connections/{created['id']}",
                                  json={"password": RO_PASSWORD}, headers=admin_headers)

    # Assert
    assert response.status_code == 200
    after = (await db.get(DbConnection, uuid.UUID(created["id"]),
                          populate_existing=True)).password_encrypted
    assert after != before  # re-encrypted (fresh token), still never returned


async def test_be_api_34_admin_only_and_tenancy(client, admin_headers, logger_headers,
                                                viewer_headers, other_admin_headers, creds,
                                                source_table):
    # Arrange
    created = await create_ok(client, admin_headers, creds, source_table)

    # Act
    codes = [
        (await client.post("/api/v1/connections/test", json=creds(),
                           headers=logger_headers)).status_code,
        (await client.get("/api/v1/connections", headers=viewer_headers)).status_code,
        (await client.patch(f"/api/v1/connections/{created['id']}", json={"status": "PAUSED"},
                            headers=other_admin_headers)).status_code,
    ]
    foreign_list = (await client.get("/api/v1/connections", headers=other_admin_headers)).json()

    # Assert
    assert codes == [403, 403, 404]
    assert foreign_list["data"] == []
