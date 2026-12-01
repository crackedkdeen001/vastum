"""End-to-end check of a running Vastum backend: every core feature over real HTTP.

Run against a server started on a seeded database (python -m app.seed.cli):

    uv run python scripts/e2e.py --base-url http://127.0.0.1:8765 \
        --db-url postgresql://vastum:vastum@localhost:5432/vastum_e2e \
        [--server-log server.log] [--skip-ai]

It starts from login, creates its own clinic for the write flows (so the seeded numbers stay
intact), and checks BE-AC-01…11 along the way. Each check prints PASS or FAIL; the exit code
is the number of failures. The database URL is used for the cross-checks BE-AC-03/05 and the
analyst role; the database link test needs the local `source_db` (see tests/support/source_db).
"""
import argparse
import csv
import io
import sys
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import psycopg

BACKEND = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))  # app settings and tests.support.source_db

LAGOS = ZoneInfo("Africa/Lagos")
DEMO = {"admin": ("admin@demo-hospital.example", "DemoAdmin#2024"),
        "logger": ("logger@demo-hospital.example", "DemoLogger#2024"),
        "viewer": ("viewer@demo-hospital.example", "DemoViewer#2024")}
PASSWORD = "E2e-Passw0rd!"

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: object = "") -> bool:
    results.append((name, bool(ok), "" if ok else str(detail)[:400]))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  -> {str(detail)[:400]}"))
    return bool(ok)


def section(title: str) -> None:
    print(f"\n== {title}")


class Api:
    def __init__(self, base_url: str):
        self.http = httpx.Client(base_url=base_url.rstrip("/") + "/api/v1", timeout=60)
        self.bodies: list[str] = []  # every response body, for the password check (AC-11)

    def call(self, method: str, path: str, token: str | None = None, **kwargs):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        response = self.http.request(method, path, headers=headers, **kwargs)
        self.bodies.append(response.text)
        return response

    def get(self, path, token=None, **kw):
        return self.call("GET", path, token, **kw)

    def post(self, path, token=None, **kw):
        return self.call("POST", path, token, **kw)

    def patch(self, path, token=None, **kw):
        return self.call("PATCH", path, token, **kw)


def code(response) -> str | None:
    try:
        return response.json()["error"]["code"]
    except Exception:  # noqa: BLE001
        return None


def login(api: Api, email: str, password: str) -> dict:
    response = api.post("/auth/login", json={"email": email, "password": password})
    return response.json() if response.status_code == 200 else {}


def now_iso(minutes_ago: int = 1) -> str:
    return (datetime.now(UTC) - timedelta(minutes=minutes_ago)).isoformat()


def event(type_: str, item_id: str, quantity: int, **fields) -> dict:
    return {"id": str(uuid.uuid4()), "type": type_, "item_id": item_id, "quantity": quantity,
            "occurred_at": now_iso(), **fields}


# ---- sections -------------------------------------------------------------------------

def auth_and_roles(api: Api) -> dict[str, str]:
    section("1. Login and tokens (seeded demo accounts)")
    tokens = {}
    for role, (email, password) in DEMO.items():
        body = login(api, email, password)
        check(f"demo {role} logs in", body.get("user", {}).get("role") == role, body)
        tokens[role] = body.get("access_token", "")
        tokens[f"{role}_refresh"] = body.get("refresh_token", "")
    wrong = api.post("/auth/login", json={"email": DEMO["admin"][0], "password": "nope"})
    check("wrong password is refused (401)", wrong.status_code == 401, wrong.text)
    me = api.get("/me", tokens["admin"])
    check("/me returns the user and facility",
          me.status_code == 200 and me.json()["facility"]["name"], me.text)
    refreshed = api.post("/auth/refresh", json={"refresh_token": tokens["admin_refresh"]})
    check("refresh gives a working access token", refreshed.status_code == 200
          and api.get("/me", refreshed.json()["access_token"]).status_code == 200, refreshed.text)
    check("no token is refused (401)", api.get("/me").status_code == 401)
    return tokens


def new_clinic(api: Api) -> dict:
    section("2. Register a new clinic, facility details")
    tag = uuid.uuid4().hex[:8]
    weak = api.post("/auth/register", json={"facility_name": "Weak", "full_name": "W",
                                            "email": f"weak-{tag}@example.com",
                                            "password": "password"})
    check("weak password is refused (422)", weak.status_code == 422, weak.text)
    response = api.post("/auth/register", json={
        "facility_name": f"E2E Clinic {tag}", "full_name": "Ada Admin",
        "email": f"admin-{tag}@example.com", "password": PASSWORD})
    check("register creates facility and admin", response.status_code == 201, response.text)
    body = response.json()
    clinic = {"tag": tag, "admin": body["access_token"], "admin_id": body["user"]["id"]}
    facility = api.get("/facility", clinic["admin"])
    check("GET /facility", facility.status_code == 200
          and facility.json()["name"] == f"E2E Clinic {tag}", facility.text)
    patched = api.patch("/facility", clinic["admin"],
                        json={"state": "Lagos", "lga": "Ikeja", "system_code": "NGA-E2E"})
    check("PATCH /facility", patched.status_code == 200
          and patched.json()["system_code"] == "NGA-E2E", patched.text)
    bad = api.patch("/facility", clinic["admin"], json={"currency": "USD"})
    check("facility currency cannot be changed (422)", bad.status_code == 422, bad.text)
    return clinic


def invites_and_users(api: Api, clinic: dict) -> None:
    section("3. Invites by link, users and roles")
    admin, tag = clinic["admin"], clinic["tag"]
    for role in ("logger", "viewer"):
        email = f"{role}-{tag}@example.com"
        invited = api.post("/users/invite", admin, json={"email": email, "role": role})
        ok = invited.status_code == 201
        check(f"invite {role}: link and mailto returned", ok and invited.json()["link"]
              and invited.json()["mailto"] == f"mailto:{email}", invited.text)
        token = invited.json()["link"].split("token=")[1]
        preview = api.get(f"/auth/invites/{token}")
        check(f"invite {role}: accept page preview", preview.status_code == 200
              and preview.json()["role"] == role, preview.text)
        accepted = api.post("/auth/accept-invite", json={
            "token": token, "password": PASSWORD, "full_name": f"{role.title()} {tag}"})
        check(f"invite {role}: accepted and logged in", accepted.status_code == 200
              and accepted.json()["user"]["role"] == role, accepted.text)
        clinic[role] = accepted.json().get("access_token", "")
        clinic[f"{role}_id"] = accepted.json().get("user", {}).get("id")
        again = api.post("/auth/accept-invite", json={"token": token, "password": PASSWORD})
        check(f"invite {role}: link is single-use", code(again) == "INVITE_INVALID", again.text)
    as_admin = api.post("/users/invite", admin, json={"email": f"boss-{tag}@example.com",
                                                      "role": "admin"})
    check("admins cannot be invited (422)", as_admin.status_code == 422, as_admin.text)
    api.post("/users/invite", admin, json={"email": f"pending-{tag}@example.com",
                                           "role": "viewer"})
    invites = api.get("/users/invites", admin).json()["data"]
    statuses = sorted(i["status"] for i in invites)
    check("invite list shows ACCEPTED and PENDING, no links",
          statuses == ["ACCEPTED", "ACCEPTED", "PENDING"]
          and all("link" not in i for i in invites), invites)
    pending = api.get("/users/invites", admin, params={"status": "PENDING"}).json()["data"]
    check("invite list filters by status", len(pending) == 1, pending)

    users = api.get("/users", admin)
    check("GET /users lists the 3 users", users.status_code == 200
          and len(users.json()["data"]) == 3, users.text)
    last = api.patch(f"/users/{clinic['admin_id']}", admin, json={"role": "logger"})
    check("last active admin cannot step down (409 LAST_ADMIN)",
          code(last) == "LAST_ADMIN", last.text)
    promoted = api.patch(f"/users/{clinic['viewer_id']}", admin, json={"role": "admin"})
    check("promote viewer to admin", promoted.status_code == 200
          and api.get("/users", clinic["viewer"]).status_code == 200, promoted.text)
    demoted = api.patch(f"/users/{clinic['viewer_id']}", admin, json={"role": "viewer"})
    check("demote back to viewer", demoted.status_code == 200
          and api.get("/users", clinic["viewer"]).status_code == 403, demoted.text)
    off = api.patch(f"/users/{clinic['logger_id']}", admin, json={"is_active": False})
    check("deactivated user loses access at once", off.status_code == 200
          and api.get("/me", clinic["logger"]).status_code == 401, off.text)
    on = api.patch(f"/users/{clinic['logger_id']}", admin, json={"is_active": True})
    check("reactivated user works again", on.status_code == 200
          and api.get("/me", clinic["logger"]).status_code == 200, on.text)


def catalogue(api: Api, clinic: dict) -> dict:
    section("4. Catalogue: departments, suppliers, items")
    admin, ids = clinic["admin"], {}
    for name in ("Emergency", "Pharmacy"):
        r = api.post("/departments", admin, json={"name": name})
        check(f"create department {name}", r.status_code == 201, r.text)
        ids[name] = r.json()["id"]
    r = api.post("/suppliers", admin, json={"name": "MedSupply Ltd", "phone": "08012345678"})
    check("create supplier", r.status_code == 201, r.text)
    ids["supplier"] = r.json()["id"]
    r = api.post("/items", admin, json={"name": "Ceftriaxone 1 g", "category": "drug",
                                         "base_unit": "vial", "pack_size": 10,
                                         "reorder_level": 20, "lead_time_days": 14})
    check("create item (drug)", r.status_code == 201, r.text)
    ids["drug"], version = r.json()["id"], r.json()["version"]
    r = api.post("/items", admin, json={"name": "Gloves", "category": "consumable",
                                         "base_unit": "pair"})
    check("create item (consumable)", r.status_code == 201, r.text)
    ids["gloves"] = r.json()["id"]
    found = api.get("/items", clinic["logger"], params={"search": "ceft"}).json()["data"]
    check("search items", [i["name"] for i in found] == ["Ceftriaxone 1 g"], found)
    r = api.patch(f"/items/{ids['drug']}", admin, json={"reorder_level": 25,
                                                        "version": version})
    check("PATCH item with current version", r.status_code == 200, r.text)
    stale = api.patch(f"/items/{ids['drug']}", admin, json={"reorder_level": 30,
                                                            "version": version})
    check("PATCH with an old version is refused (STALE_VERSION)",
          code(stale) == "STALE_VERSION", stale.text)
    return ids


def ledger(api: Api, clinic: dict, ids: dict) -> None:
    section("5. Stock events and rules (BE-AC-01, 02, 07)")
    logger = clinic["logger"]
    today = datetime.now(LAGOS).date()

    def post(payload, token=logger):
        return api.post("/events", token, json=payload)

    r = post(event("STOCK_IN", ids["drug"], 30, batch_number="CF-A",
                   expiry_date=(today + timedelta(days=60)).isoformat(),
                   unit_cost_kobo=50_000, supplier_id=ids["supplier"]))
    check("stock in batch A", r.status_code == 201
          and r.json()["events"][0]["status"] == "ACCEPTED", r.text)
    r = post(event("STOCK_IN", ids["drug"], 50, batch_number="CF-B",
                   expiry_date=(today + timedelta(days=200)).isoformat(), unit_cost_kobo=50_000))
    check("stock in batch B", r.status_code == 201, r.text)
    no_expiry = post(event("STOCK_IN", ids["drug"], 5, batch_number="CF-X",
                           unit_cost_kobo=50_000))
    check("drug without expiry is refused (EXPIRY_REQUIRED)",
          no_expiry.json()["events"][0].get("reject_reason") == "EXPIRY_REQUIRED",
          no_expiry.text)

    usage = event("USAGE", ids["drug"], 40, department_id=ids["Emergency"])
    r = post(usage)
    parts = r.json()["events"]
    check("usage without batch is split FEFO across batches",
          len(parts) == 2 and sorted(p["quantity"] for p in parts) == [10, 30]
          and len({p["group_id"] for p in parts}) == 1, parts)
    again = post(usage)
    check("BE-AC-01: posting the same event twice stores it once",
          again.status_code in (200, 201) and [p["id"] for p in again.json()["events"]]
          == [p["id"] for p in parts], again.text)

    too_much = post(event("USAGE", ids["drug"], 1_000, department_id=ids["Emergency"]))
    stored = too_much.json()["events"][0]
    check("BE-AC-02: usage above on-hand is REJECTED with INSUFFICIENT_STOCK",
          stored["status"] == "REJECTED" and stored["reject_reason"] == "INSUFFICIENT_STOCK",
          stored)
    no_reason = post(event("WASTE", ids["drug"], 1, department_id=ids["Emergency"]))
    check("waste without reason is refused (REASON_REQUIRED)",
          no_reason.json()["events"][0].get("reject_reason") == "REASON_REQUIRED",
          no_reason.text)
    waste = post(event("WASTE", ids["drug"], 5, department_id=ids["Emergency"],
                       waste_reason="DAMAGED"))
    w = waste.json()["events"][0]
    check("waste value = quantity × batch unit cost", w["waste_value_kobo"] == 5 * 50_000, w)
    r = post(event("TRANSFER", ids["drug"], 3, department_id=ids["Pharmacy"],
                   to_department_id=ids["Emergency"]))
    check("transfer between departments", r.json()["events"][0]["status"] == "ACCEPTED",
          r.text)
    reversed_ = api.post(f"/events/{w['id']}/reverse", logger, json={"note": "Logged twice"})
    check("logger reverses own waste", reversed_.status_code == 201, reversed_.text)
    twice = api.post(f"/events/{w['id']}/reverse", logger, json={"note": "Again"})
    check("second reversal is refused (ALREADY_REVERSED)",
          code(twice) == "ALREADY_REVERSED", twice.text)
    r = post(event("COUNT_ADJUST", ids["drug"], 38))
    check("count adjust to a counted 38", r.json()["events"][0]["status"] == "ACCEPTED",
          r.text)
    stock = {s["item_id"]: s for s in api.get("/stock", logger).json()["data"]}
    check("stock on hand is derived from events (80 − 40 → counted 38)",
          stock[ids["drug"]]["on_hand"] == 38, stock.get(ids["drug"]))
    batches = api.get(f"/stock/{ids['drug']}/batches", logger)
    check("batches with on-hand and expiry", batches.status_code == 200
          and sum(b["on_hand"] for b in batches.json()["data"]) == 38, batches.text)
    history = api.get("/events", logger, params={"item_id": ids["drug"]})
    check("event history lists the item's events", history.status_code == 200
          and len(history.json()["data"]) >= 8, history.text)

    writes = [("POST", "/events", event("USAGE", ids["drug"], 1)),
              ("POST", "/items", {"name": "X", "category": "drug", "base_unit": "x"}),
              ("POST", "/departments", {"name": "X"}),
              ("PATCH", "/facility", {"name": "X"}),
              ("POST", "/users/invite", {"email": "x@example.com", "role": "viewer"}),
              ("POST", "/ai/run", None),
              ("POST", "/sync/push", {"device_id": "v", "events": []})]
    refused = [(m, p, api.call(m, p, clinic["viewer"], json=b).status_code)
               for m, p, b in writes]
    check("BE-AC-07: a viewer gets FORBIDDEN on write endpoints",
          all(status == 403 for _, _, status in refused), refused)


def sync(api: Api, clinic: dict, ids: dict) -> None:
    section("6. Offline sync (BE-AC-04)")
    logger = clinic["logger"]
    # Delivered before the outbox's first event: events are validated as of when they
    # happened (BE-RULE-07), so usage logged before the delivery would be refused.
    r = api.post("/events", logger, json=event("STOCK_IN", ids["gloves"], 500,
                                               batch_number="GL-1", unit_cost_kobo=2_000,
                                               occurred_at=now_iso(400)))
    check("stock in gloves for the outbox", r.status_code == 201, r.text)
    good = [event("USAGE", ids["gloves"], 1, department_id=ids["Pharmacy"],
                  occurred_at=now_iso(300 - n)) for n in range(197)]
    bad = [event("USAGE", ids["gloves"], 0),
           event("USAGE", str(uuid.uuid4()), 1),
           event("WASTE", ids["gloves"], 1)]
    pushed = api.post("/sync/push", logger, json={"device_id": f"tablet-{clinic['tag']}",
                                                  "events": good[:100] + bad + good[100:]})
    out = pushed.json().get("results", [])
    accepted = [r for r in out if r["status"] == "ACCEPTED"]
    rejected = [r for r in out if r["status"] != "ACCEPTED"]
    check("BE-AC-04: 200 offline events with 3 invalid → 197 accepted, 3 reasons",
          pushed.status_code == 200 and len(accepted) == 197 and len(rejected) == 3
          and all(r.get("reject_reason") for r in rejected), (pushed.status_code,
                                                              len(accepted), rejected))
    since, pages, items = None, 0, set()
    while True:
        page = api.get("/sync/pull", logger, params={"since": since} if since else {}).json()
        pages += 1
        items |= {i["id"] for i in page["items"]}
        if page["next_cursor"] is None:
            break
        since = page["next_cursor"]
    check("pull pages to the end with catalogue and stock snapshot",
          {ids["drug"], ids["gloves"]} <= items and page["stock_snapshot"] is not None, pages)
    again = api.get("/sync/pull", logger, params={"since": page["cursor"]}).json()
    check("a pull from the stored cursor has nothing new",
          not any(again[k] for k in ("items", "departments", "suppliers", "batches",
                                     "stock_events")), again)


def file_import(api: Api, clinic: dict) -> None:
    section("7. File import (BE-AC-08)")
    admin = clinic["admin"]
    header = ["Date", "Item", "Type", "Qty", "Batch", "Expiry", "Price", "Department",
              "Supplier", "Reason", "Category", "Unit"]
    rows = [["2025-03-01", "Paracetamol 500 mg", "Received", "200", "PA-1", "2027-01-31",
             "15", "Pharmacy", "MedSupply Ltd", "", "drug", "tablet"],
            ["2025-03-05", "Paracetamol 500 mg", "Issued", "40", "", "", "", "Pharmacy",
             "", "", "drug", "tablet"],
            ["2025-03-09", "Paracetamol 500 mg", "Wasted", "5", "PA-1", "", "", "Pharmacy",
             "", "Damaged", "drug", "tablet"]]
    buf = io.StringIO()
    csv.writer(buf).writerows([header, *rows])
    data = buf.getvalue().encode()
    mapping = {"columns": {"occurred_at": "Date", "item_name": "Item", "event_type": "Type",
                           "quantity": "Qty", "batch_number": "Batch",
                           "expiry_date": "Expiry", "unit_cost": "Price",
                           "department_name": "Department", "supplier_name": "Supplier",
                           "waste_reason": "Reason", "category": "Category",
                           "base_unit": "Unit"}}

    def run_import():
        job = api.post("/imports", admin, files={"file": ("stock.csv", data)})
        if job.status_code != 201:
            return job, None
        preview = api.post(f"/imports/{job.json()['id']}/preview", admin,
                           json={"column_mapping": mapping})
        if preview.status_code != 200:
            return preview, None
        return preview, api.post(f"/imports/{job.json()['id']}/commit", admin)

    preview, first = run_import()
    check("upload and preview (dry run)", preview.status_code == 200, preview.text)
    check("commit imports 3 rows", first is not None and first.status_code == 200
          and first.json()["rows_imported"] == 3, first.text if first else preview.text)
    _, second = run_import()
    check("BE-AC-08: importing the same file again imports nothing new",
          second is not None and second.json()["rows_imported"] == 0
          and second.json()["rows_duplicate"] == 3, second.text if second else "")


def database_link(api: Api, clinic: dict, source_dsn: str) -> list[str]:
    section("8. Direct database link (BE-AC-09, 10)")
    from tests.support import source_db as src

    src.ensure_roles()
    host, port = src.host_port()
    admin = clinic["admin"]

    def creds(user, password):
        return {"db_type": "POSTGRESQL", "host": host, "port": port,
                "database_name": src.SOURCE_DB, "username": user, "password": password}

    table = src.new_table()
    table.create()  # first: an account is judged by its rights on the tables that exist
    recent = datetime.now(LAGOS).date() - timedelta(days=30)  # links read the last 12 months
    try:
        rw = api.post("/connections/test", admin, json=creds(src.RW_USER, src.RW_PASSWORD))
        check("BE-AC-09: a read-write account is refused (NOT_READ_ONLY)",
              code(rw) == "NOT_READ_ONLY", rw.text)
        table.insert({"id": 1, "txn_date": recent, "item": "Syringe 5 ml",
                      "txn_type": "Received", "qty": 100, "batch_no": "SY-1",
                      "expiry": date(2028, 1, 1), "unit_price": 30, "ward": "Pharmacy"},
                     {"id": 2, "txn_date": recent + timedelta(days=1), "item": "Syringe 5 ml",
                      "txn_type": "Issued", "qty": 10, "batch_no": None, "expiry": None,
                      "unit_price": None, "ward": "Emergency"})
        ok = api.post("/connections/test", admin, json=creds(src.RO_USER, src.RO_PASSWORD))
        check("read-only account connects and lists tables", ok.status_code == 200
              and table.name in ok.json()["tables"], ok.text)
        created = api.post("/connections", admin, json={
            **creds(src.RO_USER, src.RO_PASSWORD), "name": "Pharmacy system",
            "source_table": table.name, "column_mapping": src.MAPPING,
            "cursor_column": "updated_at"})
        check("create the link", created.status_code == 201, created.text)
        cid = created.json()["id"]

        def sync_and_wait():
            started = api.post(f"/connections/{cid}/sync", admin)
            if started.status_code != 200:
                return started.json()
            run_id = started.json()["id"]
            for _ in range(60):
                runs = api.get(f"/connections/{cid}/runs", admin).json()["data"]
                run = next(r for r in runs if r["id"] == run_id)
                if run["status"] != "RUNNING":
                    return run
                time.sleep(1)
            return run

        first = sync_and_wait()
        check("first sync imports the 2 rows", first.get("status") == "SUCCEEDED"
              and first.get("rows_imported") == 2, first)
        second = sync_and_wait()
        check("BE-AC-10: a second sync of an unchanged table imports nothing",
              second.get("status") == "SUCCEEDED" and second.get("rows_imported") == 0,
              second)
        table.insert({"id": 3, "txn_date": recent + timedelta(days=2), "item": "Syringe 5 ml",
                      "txn_type": "Issued", "qty": 5, "batch_no": None, "expiry": None,
                      "unit_price": None, "ward": "Emergency"})
        third = sync_and_wait()
        check("BE-AC-10: a row added to the source appears after the next sync",
              third.get("rows_imported") == 1, third)
    finally:
        table.drop()
    return [src.RO_PASSWORD, src.RW_PASSWORD]


def analytics(api: Api, tokens: dict, db_url: str) -> None:
    section("9. Analytics on the seeded hospital (BE-AC-03, 05) and the analyst role")
    admin = tokens["admin"]
    facility_id = api.get("/me", admin).json()["facility"]["id"]
    end = datetime.now(LAGOS).date() - timedelta(days=1)
    period = {"from": "2018-01-01", "to": end.isoformat()}
    summary = api.get("/analytics/summary", admin, params=period)
    s = summary.json()
    check("summary over the whole seeded period", summary.status_code == 200
          and s["total_spend_kobo"] > 0 and s["waste_value_kobo"] > 0
          and s["stockout_events"] > 0, s)
    with psycopg.connect(db_url) as conn:
        spend, waste = conn.execute("""
            SELECT COALESCE(SUM(e.quantity::bigint * b.unit_cost_kobo)
                            FILTER (WHERE e.type = 'STOCK_IN'), 0),
                   COALESCE(SUM(e.quantity::bigint * b.unit_cost_kobo)
                            FILTER (WHERE e.type = 'WASTE'), 0)
            FROM stock_event e JOIN batch b ON b.id = e.batch_id
            WHERE e.facility_id = %s AND e.status = 'ACCEPTED'
              AND NOT EXISTS (SELECT 1 FROM stock_event r WHERE r.reverses_event_id = e.id
                              AND r.status = 'ACCEPTED')
              AND (e.occurred_at AT TIME ZONE 'Africa/Lagos')::date BETWEEN %s AND %s""",
            (facility_id, date(2018, 1, 1), end)).fetchone()
        check("BE-AC-05: summary totals equal totals computed from the raw ledger",
              (s["total_spend_kobo"], s["waste_value_kobo"]) == (spend, waste),
              ((s["total_spend_kobo"], s["waste_value_kobo"]), (spend, waste)))
        wrong = conn.execute("SELECT count(*) FROM vw_waste_detail WHERE value_kobo <> "
                             "quantity::bigint * unit_cost_kobo").fetchone()[0]
        total = conn.execute("SELECT count(*) FROM vw_waste_detail").fetchone()[0]
        check(f"BE-AC-03: waste value = quantity × unit cost for all {total:,} waste events",
              total > 0 and wrong == 0, wrong)
    for group in ("item", "category", "department", "reason", "month"):
        r = api.get("/analytics/waste", admin, params={**period, "group_by": group})
        check(f"waste breakdown by {group}", r.status_code == 200 and r.json()["data"], r.text)
    trend = api.get("/analytics/trend", admin, params={**period, "interval": "month"})
    check("monthly trend", trend.status_code == 200 and len(trend.json()["data"]) > 80,
          trend.text[:200])
    risk = api.get("/analytics/expiry-risk", tokens["viewer"], params={"days": 90})
    check("expiry risk (viewer can read)", risk.status_code == 200, risk.text[:200])
    check("dashboard config", api.get("/config/dashboard", admin).status_code == 200)

    from app.core.config import get_settings
    password = get_settings().analyst_db_password
    if not password:
        check("analyst role (ANALYST_DB_PASSWORD not set: skipped)", True)
        return
    analyst_url = psycopg.conninfo.make_conninfo(db_url, user="analyst_ro", password=password)
    with psycopg.connect(analyst_url) as conn:
        rows = conn.execute("SELECT count(*) FROM vw_event_valued").fetchone()[0]
        check("analyst_ro reads the views", rows > 0, rows)
        try:
            conn.execute("SELECT 1 FROM stock_event LIMIT 1")
            check("analyst_ro is denied the base tables", False, "read stock_event")
        except psycopg.errors.InsufficientPrivilege:
            check("analyst_ro is denied the base tables", True)


def ai(api: Api, tokens: dict) -> None:
    section("10. AI job on the seeded hospital (BE-AC-06) with Gemini")
    admin = tokens["admin"]
    started = api.post("/ai/run", admin)
    check("POST /ai/run starts a job", started.status_code == 200
          and started.json()["status"] == "RUNNING", started.text)
    job_id, job = started.json()["job_id"], {}
    t0 = time.monotonic()
    while time.monotonic() - t0 < 600:
        job = api.get(f"/ai/jobs/{job_id}", tokens["viewer"]).json()
        if job["status"] != "RUNNING":
            break
        time.sleep(3)
    print(f"     job: {job} ({time.monotonic() - t0:.0f}s)")
    check("the job succeeds", job.get("status") == "SUCCEEDED", job)
    recs = api.get("/recommendations", tokens["logger"],
                   params={"status": "OPEN", "limit": 200}).json()["data"]
    # Gemini only rewords new or changed recommendations, so a re-run may call it 0 times;
    # the stored text shows whether the model wrote it (it differs from the template).
    from app.services.ai.explain import ExplainInput, template_text
    by_model = [r for r in recs if (r["title"], r["explanation"]) != template_text(
        ExplainInput(r["type"], r["item_name"], r["department_name"], r["evidence"]))]
    check("Gemini wrote some explanations (the rest use the template)", by_model,
          (job.get("explained_by_model"), len(recs)))
    types = {r["type"] for r in recs}
    check("BE-AC-06: ≥ 5 OPEN recommendations incl. EXPIRY_RISK, REORDER, WASTE_ANOMALY",
          len(recs) >= 5 and {"EXPIRY_RISK", "REORDER", "WASTE_ANOMALY"} <= types,
          (len(recs), types))
    savings = [r["estimated_saving_kobo"] for r in recs if r["estimated_saving_kobo"]]
    check("recommendations are ordered by saving", savings == sorted(savings, reverse=True))
    for r in recs[:3]:
        print(f"     [{r['type']}] {r['title']} — {r['explanation']}")
    item_rec = next((r for r in recs if r["item_id"]), None)
    if item_rec:
        f = api.get("/forecasts", tokens["viewer"], params={"item_id": item_rec["item_id"]})
        check("forecast: 8 weeks ahead + 12 weeks actual", f.status_code == 200
              and len(f.json()["forecast"]) == 8 and len(f.json()["actual"]) == 12, f.text)
        denied = api.patch(f"/recommendations/{item_rec['id']}", tokens["logger"],
                           json={"status": "DONE"})
        check("only admins mark recommendations", denied.status_code == 403, denied.text)
        done = api.patch(f"/recommendations/{item_rec['id']}", admin, json={"status": "DONE"})
        check("admin marks a recommendation DONE", done.status_code == 200
              and done.json()["status"] == "DONE", done.text)
    rerun = api.post("/ai/run", admin).json()
    while api.get(f"/ai/jobs/{rerun['job_id']}", admin).json()["status"] == "RUNNING":
        time.sleep(3)
    after = api.get("/recommendations", admin, params={"status": "OPEN", "limit": 200})
    keys = [(r["type"], r["item_id"], r["department_id"]) for r in after.json()["data"]]
    check("a second run adds no duplicates, and the DONE one stays away",
          len(keys) == len(set(keys)) and (item_rec is None or item_rec["id"] not in
                                           {r["id"] for r in after.json()["data"]}), keys)


def alerts_and_health(api: Api, tokens: dict) -> None:
    section("11. Alerts and health")
    r = api.get("/alerts", tokens["admin"])
    check("admin alert list", r.status_code == 200, r.text)
    check("alerts are admin-only", api.get("/alerts", tokens["logger"]).status_code == 403)
    h = api.get("/health")
    check("health: API and database", h.status_code == 200
          and h.json() == {"status": "ok", "db": "ok"}, h.text)


def secrets_never_exposed(api: Api, passwords: list[str], server_log: str | None) -> None:
    section("12. Secrets (BE-AC-11)")
    leaked = [p for p in passwords if any(p in body for body in api.bodies)]
    check("BE-AC-11: no API response contains a connection password", not leaked, leaked)
    if server_log:
        with open(server_log, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        check("BE-AC-11: no server log line contains a connection password",
              not [p for p in passwords if p in text])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--db-url", required=True, help="libpq URL of the app database")
    parser.add_argument("--server-log", default=None)
    parser.add_argument("--skip-ai", action="store_true")
    args = parser.parse_args()
    api = Api(args.base_url)
    tokens = auth_and_roles(api)
    clinic = new_clinic(api)
    invites_and_users(api, clinic)
    ids = catalogue(api, clinic)
    ledger(api, clinic, ids)
    sync(api, clinic, ids)
    file_import(api, clinic)
    passwords = database_link(api, clinic, args.db_url)
    analytics(api, tokens, args.db_url)
    if not args.skip_ai:
        ai(api, tokens)
    alerts_and_health(api, tokens)
    secrets_never_exposed(api, passwords, args.server_log)
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed")
    for name, _, detail in failed:
        print(f"  FAIL {name}: {detail}")
    return len(failed)


if __name__ == "__main__":
    sys.exit(main())
