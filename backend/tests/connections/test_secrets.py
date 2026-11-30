"""BE-AC-11: no API response or log line contains a connection password."""
import logging

from tests.support.connection_helpers import create_ok, sync
from tests.support.source_db import RO_PASSWORD, RO_USER, RW_PASSWORD, RW_USER, disable_login


async def test_be_ac_11_password_never_appears_in_responses_or_logs(client, db, admin_headers,
                                                                    creds, source_table, caplog):
    # Arrange
    caplog.set_level(logging.DEBUG)
    bodies: list[str] = []
    import datetime as dt
    source_table.insert({"id": 1, "txn_date": dt.date.today(), "item": "Gloves",
                         "txn_type": "Received", "qty": 5})

    # Act: the whole lifecycle, including failures
    for payload in (creds(), creds(RW_USER, RW_PASSWORD), creds(password="wrong-pw-x")):
        bodies.append((await client.post("/api/v1/connections/test", json=payload,
                                          headers=admin_headers)).text)
    bodies.append((await client.post("/api/v1/connections/preview",
                                     json={**creds(), "source_table": source_table.name},
                                     headers=admin_headers)).text)
    conn = await create_ok(client, admin_headers, creds, source_table)
    bodies.append(str(conn))
    bodies.append((await client.get("/api/v1/connections", headers=admin_headers)).text)
    bodies.append((await client.patch(f"/api/v1/connections/{conn['id']}",
                                      json={"password": RO_PASSWORD},
                                      headers=admin_headers)).text)
    await sync(db, conn["id"])
    disable_login(RO_USER)
    await sync(db, conn["id"])
    bodies.append((await client.get(f"/api/v1/connections/{conn['id']}/runs",
                                    headers=admin_headers)).text)
    bodies.append((await client.get("/api/v1/connections", headers=admin_headers)).text)

    # Assert
    everything = "\n".join(bodies) + "\n" + caplog.text
    for secret in (RO_PASSWORD, RW_PASSWORD, "wrong-pw-x"):
        assert secret not in everything
