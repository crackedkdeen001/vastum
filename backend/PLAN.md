# Vastum backend: implementation plan

The phased build plan for the backend, showing what is done and what is still to do.
Requirements live in [`Functional Spec — Backend.md`](./Functional%20Spec%20—%20Backend.md) (IDs `BE-*`), with metric formulas in the Data Analysis spec (`DA-MET`). If the plan and a spec disagree, the spec wins.

_Last updated: 2026-12-01_

## Status at a glance

| Phase | Scope | Spec IDs | Status |
|---|---|---|---|
| 0 | Scaffold, error shape, test harness, Render deploy files | BE-0 | ✅ Done ([PR #1](https://github.com/crackedkdeen001/vastum/pull/1)) |
| 1 | Data model (core), auth, catalogue | BE-DM-01…05, 12 · BE-AUTH-01…03 · BE-API-01…08 · BE-SYNC-04 | ✅ Done ([PR #1](https://github.com/crackedkdeen001/vastum/pull/1)) |
| 2 | Ledger: batches, stock events, rules, stock API | BE-DM-06/07 · BE-RULE-01…06, 08 · BE-API-10…15 · BE-VIEW-02 | ✅ Done (committed on `backend/phase-2`, not pushed) |
| 2b | Invites by email (Resend) with outbox, retries and backoff | BE-API-05, 05a–c · BE-DM-15/16 · BE-MAIL-01…08 | ✅ Done (branch `backend/phase-2b`, not committed) |
| 3 | Offline sync: push, pull, late events, clock skew, alerts | BE-SYNC-01…07 · BE-RULE-07 · BE-AUTH-04 · BE-DM-11 · BE-API-37/38 | ✅ Done (branch `backend/phase-3`, not committed) |
| 4 | Analytics views and API, analyst read-only role | BE-VIEW-01…07, 09…11 · BE-API-20…23, 31 · BE-RULE-09, 10 · BE-AC-03, 05 | ✅ Done ([PR #14](https://github.com/crackedkdeen001/vastum/pull/14)) |
| 5 | Seed generator (placeholder DA-SYN params) | BE-SEED-01…05 | ✅ Done ([PR #15](https://github.com/crackedkdeen001/vastum/pull/15)) |
| 6 | AI job: forecasts, recommendations, Gemini text | BE-AI-01…08 · BE-API-24…27, 39 · BE-DM-09, 10, 17 · BE-VIEW-08, 10 · BE-AC-06 | ✅ Done (branch `backend/phase-6`) |
| 7 | File import (CSV / spreadsheet) | BE-IMP-01…06 · BE-API-28…30, 30a · BE-DM-08 | ✅ Done (branch `backend/phase-7`) |
| 8 | Direct database link (PostgreSQL / MySQL, scheduled sync) | BE-DM-13/14 · BE-IMP-07…13 · BE-API-32…36 · BE-AC-09…11 | ✅ Done (branch `backend/phase-8`, not committed) |
| 9 | Acceptance pass, seed up to yesterday, end-to-end script | BE-AC-01…11 · BE-SEED-02 | ✅ Done (branch `backend/phase-9`) |

**Tests:** 767 passing (Phases 0–9 and the admin gaps), plus the live end-to-end script (93 checks).

---

## Decisions made

| Topic | Decision |
|---|---|
| Stack | Python 3.12, FastAPI, Pydantic v2, PostgreSQL, uv |
| Async | Fully async: SQLAlchemy 2 async (`AsyncSession`) with the psycopg 3 async driver, async routes, async Alembic env. CPU-bound work (argon2) runs in worker threads (`anyio.to_thread`) |
| Hosting | Backend and database on **Render, free tier**, via the `render.yaml` Blueprint. Frontend on **Vercel**, with CORS wiring to be finished later |
| LLM | **Gemini free tier** writes recommendation titles and explanations only, with a template fallback (BE-AI-06) |
| Seed data | Placeholder DA-SYN parameter files until the analyst delivers `item_parameters.csv` / `region_drivers.csv`, which then replace them with no code change |
| Invite flow | **Invite by link (current):** the admin enters an email and role (logger or viewer), and gets back a single-use sign-up link. The frontend writes the message and opens the admin's mail app (`mailto`). Vastum sends no email. *(Earlier: invite by email through **Resend**. `POST /users/invite` returns an empty 200 with a `Location` header. The link opens `{FRONTEND_URL}/invite/accept?token=…`. Pending invites live in an `invitation` table, and the user row is created on accept. Emails go through a transactional outbox with retries and backoff (BE-MAIL). This replaced the earlier temporary-password flow, and was itself replaced by invite links.)* |
| Count adjustments | Item-level counts allowed without `batch_id`: a shortfall comes off batches in FEFO order (split with a shared `group_id`), a surplus goes to the newest batch, and each one is written to the application log. Zero-difference counts are stored with quantity 0. Recorded in BE-RULE-02 / BE-DM-07 |
| DB link in MVP | Direct read-only PostgreSQL/MySQL link is MVP (PRD F7 updated) |
| Alerts | The `alert` table is MVP for `CONNECTION_FAILING` (BE-IMP-12) and `STOCK_CONFLICT` (BE-RULE-07), with a `connection_id` field. The other alert types and the alerts screen stay Post-MVP. Recorded in BE-DM-11 |
| Catalogue versions | `version` on departments, items and suppliers (per BE-SYNC-04). A PATCH without `version` means last write wins |
| Migrations | Each phase adds only the tables it needs (rather than one big migration in Phase 1) |

## Working method (TDD)

1. **Before each phase**, draft a plan: what will be built, which spec IDs it covers, and which files change. Get approval before building.
2. **For each feature**, write the tests first in **Arrange / Act / Assert** form, see them fail, implement, see them pass, then refactor.
3. **Test names carry spec IDs**, e.g. `test_be_sync_04_patch_with_stale_version_returns_current_record`.
4. **Every bug** gets a regression test first (`test_regression_*`), then the fix, then a full re-run.
5. **A phase is done** only when the full suite is green, lint (`ruff`) is clean, and a live smoke test passes.

## Test layout

Tests are grouped by category. Run one group with `uv run pytest tests/<group>`.

| Folder | What it covers | Tests |
|---|---|---|
| `tests/core/` | App plumbing and BE-0 conventions: config (Render URL normalisation, secrets, CORS list), CORS, error shape, health, pagination, log redaction and app logging | 29 |
| `tests/auth/` | Register, login, refresh, `/me`, token rules, password policy (BE-AUTH, BE-API-01…04), and invites: invite, preview, accept, status (BE-API-05/05a–c) | 63 |
| `tests/catalogue/` | Departments, items, suppliers: CRUD, soft delete, versions / `STALE_VERSION`, tenancy, permissions (BE-API-06…08) | 54 |
| `tests/ledger/` | Stock events and rules: stock in, usage/waste, count adjust, transfer, reversal, idempotency, the events and stock APIs, immutability, the import balance cache, regressions (BE-RULE, BE-API-10…15) | 110 |
| `tests/sync/` | Offline sync: push, pull and cursor paging, late events and conflicts, clock skew (BE-SYNC, BE-RULE-07, BE-AC-04) | 36 |
| `tests/alerts/` | Admin alert list and mark-as-read (BE-API-37/38) | 5 |
| `tests/connections/` | Database link: PostgreSQL adapter (real `source_db`), MySQL adapter (fake driver), API, syncs, failures and recovery, secrets never exposed, CLI (BE-IMP-07…13, BE-AC-09…11) | 50 |
| `tests/analytics/` | Analytics views (BE-VIEW-01, 03…07, 09…11) with hand-computed DA-MET numbers, reversals netted out, Lagos-day boundaries, FEFO expiry risk and expired-on-shelf (BE-RULE-09), stockouts (BE-RULE-10), tenancy, the analyst role (reads views, denied base tables), the analytics and dashboard-config APIs (BE-API-20…23, 31), BE-AC-03 and BE-AC-05 | 89 |
| `tests/seed/` | Seed generator: parameter-file loader and its errors, the pure simulation (determinism, drivers, noise, lead times, shelf life, ordering, panic buying, other waste, DA-SYN-08 calibration), the generator through the real ledger (counts, roles, plan-vs-ledger agreement, no negative batches, determinism), reset and the run-twice guard, the CLI, validation helpers, the three planted stories (BE-SEED-01…05, DA-SYN) | 80 |
| `tests/ai/` | AI job: forecast methods, the four rules with hand-computed numbers, the explanation guard and call cap (fake model), the job (de-duplication, 7-day cooldown, as-of date, job record, failures, tenancy, agreement with `vw_expiry_risk`), the forecast, recommendation and AI-run APIs, the sync pull's recommendations, the nightly schedule and CLI (BE-AI-01…08, BE-API-24…27, 39, BE-AC-06) | 81 |
| `tests/acceptance/` | Acceptance criteria not covered elsewhere: BE-AC-07 (a viewer gets FORBIDDEN on every write route, read from the app). See the Phase 9 map for the others | 1 |
| `tests/admin/` | Facility details, the user list and role/active changes with the last-admin guard, the invite list (BE-API-40…43) | 34 |
| `tests/imports/` | File import: reading CSV and spreadsheets, mapping and suggestions, row parsing, upload, preview, commit, duplicates (BE-IMP, BE-API-28…30a, BE-AC-08) | 122 |
| `tests/support/` | Shared helpers, not tests: `factories.py`, `ledger_helpers.py`, `invite_helpers.py`, `sync_helpers.py`, `import_helpers.py`, `analytics_helpers.py`, `ai_helpers.py` | — |

New tests go in the folder for their category. Regression tests are named `test_regression_*` and sit next to the feature they guard.

## Cross-cutting design

- **Errors (BE-0).** `AppError(code, message, status, details)`. All errors render as `{"error": {code, message, details}}`, including validation (422), 401/403/404/405, and unhandled errors (`INTERNAL_ERROR`, with no internals leaked).
- **Tenancy.** Every query filters on the caller's `facility_id`. Another facility's row returns 404, or `INVALID_REFERENCE` for events.
- **Pagination.** Opaque base64 keyset cursor; responses are `{data: [...], next_cursor}`. Default limit 50, max 200.
- **Time.** `timestamptz` stored in UTC. Every API timestamp is returned in UTC (`UTCDateTime`), and DB sessions run in UTC. Reporting uses Africa/Lagos dates.
- **Money.** Integer kobo everywhere. Never floats.
- **Sync cursor (BE-DM-12).** A global `sync_seq` sequence, assigned by a BEFORE INSERT/UPDATE trigger on each table that clients sync.
- **Concurrency.** `pg_advisory_xact_lock` per item around validate-and-insert. Each event commits on its own. Verified with concurrent requests.

## Local development

```bash
# DB: local Postgres (role vastum / databases vastum, vastum_test, source_db), or `docker compose up -d db`
cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run fastapi dev app/main.py   # http://localhost:8000/docs
uv run pytest                    # uses vastum_test, rolls back per test
uv run ruff check app tests
```

Deploying to Render is covered in [`README.md`](./README.md#deploy-on-render).

---

## Phase 0: Scaffold ✅

**Built:**
- `app/main.py`: `create_app(settings)`, all routes under `/api/v1`, CORS middleware, error handlers.
- `app/core/config.py`: pydantic-settings. Rewrites Render-style `postgres://` URLs to `postgresql+psycopg://`, parses `CORS_ORIGINS`, and refuses to start in production with a `JWT_SECRET` under 32 characters.
- `app/core/db.py`: async engine (small pool for Render), `async_sessionmaker`, `get_db`.
- `app/core/errors.py`: the single error shape.
- `app/api/v1/health.py`: `GET /api/v1/health` checks the database.
- `alembic/` with an async env; `0000_initial` (empty).
- `tests/conftest.py`: migrates `vastum_test` once. Each test gets its own connection and an outer transaction that is rolled back, plus an `httpx.AsyncClient` against the app.
- Deploy files: `render.yaml` (`vastum-db` + `vastum-api`, free tier), `scripts/start.sh` (migrate, then uvicorn on `$PORT`), `docker-compose.yml`, `.python-version` (3.12).

**Tests:** `test_health.py`, `test_errors.py`, `test_config.py`, `test_cors.py`.

## Phase 1: Data model, auth, catalogue ✅

**Built:**
- Migration `0001_core`: `facility`, `app_user`, `department`, `item`, `supplier`.
  - CHECK constraints on role, category and the numeric fields.
  - Unique `lower(email)`, and unique `(facility_id, lower(name))` on the catalogue tables.
  - The `sync_seq` sequence plus `assign_sync_seq` / `touch_row` triggers.
- `app/core/security.py`:
  - argon2id hashing, with async wrappers that run in a worker thread.
  - 15 min access and 30 day refresh JWTs, with a `typ` claim so neither can stand in for the other.
- `app/core/deps.py`: `current_user`, `require_role`, `AdminOnly`, `AnyRole`.
- `app/core/pagination.py`: keyset on `(lower(name), id)`.
- `app/api/v1/auth.py`:
  - register (creates the facility and its admin), login (same timing whether or not the email exists), refresh, `/me`.
  - invite, with a temporary password.
- `app/api/v1/catalogue.py` + `app/services/catalogue.py`:
  - departments, items (`?search=` with wildcards escaped, `?category=`), suppliers.
  - Admin-only writes, soft delete, and `STALE_VERSION` on a stale PATCH.

**Tests:** `test_auth.py`, `test_users.py`, `test_catalogue.py` (parametrized over all three resources), `test_pagination.py`.

**Regressions fixed:**
- PATCH required `name`, which broke soft delete.
- `null` on a required field reached the database instead of returning a 422.

## Phase 2: Ledger and events ✅

**Built:**
- Migration `0002_ledger`:
  - The `batch` table, unique on `(facility_id, item_id, batch_number)`.
  - The `stock_event` table, with CHECK constraints for type, reason, source, status, quantity, required batch and count sign.
  - A unique index allowing one accepted reversal per event.
  - Sync triggers on both tables.
  - An **immutability trigger** that blocks UPDATE and DELETE on `stock_event` (BE-0).
  - `ledger_effective_event`: accepted events, net of reversals, with `signed_qty`.
  - `vw_stock_on_hand` (BE-VIEW-02), using a LATERAL per-batch sum so item and facility filters stay cheap.
- `app/services/ledger.py`, the single home of the rules. `apply_event(db, actor, data, source=..., now=...)` works through:
  1. A duplicate id returns the stored result, with all split parts in order (RULE-06).
  2. An unknown or foreign item gets a 422 and isn't stored.
  3. The item is locked (`pg_advisory_xact_lock`) so concurrent requests can't double-spend stock.
  4. Common checks: quantity, inactive item, department references.
  5. A handler for each event type:
     - STOCK_IN creates or reuses the batch. A reused batch keeps its expiry and cost. Missing expiry on a drug is `EXPIRY_REQUIRED`. An already-expired batch gets the `EXPIRED_ON_ARRIVAL` warning.
     - USAGE and WASTE auto-pick earliest expiry first, falling back to earliest received, and split with a shared `group_id`. USAGE skips expired batches.
     - COUNT_ADJUST works at batch level or item level, and records zero-difference counts. Item-level counts are logged on the `app.ledger` logger.
     - TRANSFER needs two different departments and doesn't change facility on-hand.
     - REVERSAL follows RULE-08.
  6. Rejections are stored with their reason code.
- `app/api/v1/events.py`:
  - `POST /events`: 201 for a new event, 200 for a replayed id. The response is `{events: [...]}` with `waste_value_kobo` and `warnings`.
  - `POST /events/bulk`: up to 200 events, applied in `occurred_at` order, each committed on its own, results returned in input order.
  - `GET /events`: filters, newest first, keyset cursor.
  - `POST /events/{id}/reverse`: errors 403 / 404 / 409 / 422.
- `app/api/v1/stock.py`:
  - `GET /stock`: per item, including items with zero stock. Filters: `item_id`, `category`, `department_id` (items with activity there) and `below_reorder`. Paginated.
  - `GET /stock/{item_id}/batches`: batches with stock, earliest expiry first, undated batches last. Paginated.
- Generic `keyset_page()` in `app/core/pagination.py`, shared by every list endpoint.

**Decisions applied:**
- Events return 201, or 200 on replay.
- `POST /events` always returns `{events: [...]}`.
- `warnings` is stored and returned. This is now in BE-DM-07 / BE-API-10.
- An unknown or foreign item gets a 422 and isn't stored.
- USAGE auto-pick skips expired batches. This is now in BE-RULE-03.
- `/stock?department_id=` means "items with activity in that department".
- Both stock endpoints are paginated.
- Stock events are immutable at the DB level.
- All defaults from the Phase 2 review apply.

**Tests:**
- `test_ledger_stock_in.py`, `test_ledger_usage_waste.py`, `test_ledger_count.py`, `test_ledger_transfer.py`, `test_ledger_reversal.py`, `test_ledger_idempotency.py` (BE-AC-01)
- `test_events_api.py` (includes BE-AC-02 and immutability), `test_stock_api.py`

**Regressions fixed:**
- Timestamps came back in the client's offset on the first response but in the DB session's time zone on a replay, so replays weren't identical. All output timestamps are now UTC, and DB sessions run in UTC.
- A rejected STOCK_IN with a foreign supplier crashed, because the code tried to clear a field the event table doesn't have.

**Verified live:**
- 20 concurrent usages against 10 in stock gave exactly 10 accepted and 10 rejected, and on-hand ended at 0.
- Migration 0002 downgrades and upgrades cleanly.

## Phase 2b: Invites by email ✅

**Flow:**
1. An admin calls `POST /users/invite` with `{email, role, full_name?}`.
2. In **one transaction**, the backend stores an `invitation` holding only the SHA-256 hash of a random token, plus an `email_outbox` row holding the token encrypted.
3. It returns an **empty 200** with a `Location` header pointing at `/api/v1/users/invites/{id}`.
4. A background task makes the first delivery attempt through Resend. A worker runs every 30 s (and on startup) to retry and recover.
5. The invitee opens `{FRONTEND_URL}/invite/accept?token=…`. The page calls `GET /auth/invites/{token}` to show the facility and role, then `POST /auth/accept-invite` with a password. That creates the user and logs them in.

**Built:**
- Migration `0003_invites`:
  - The `invitation` table, with at most one pending invite per email.
  - The `email_outbox` table. A database CHECK forces the payload to be wiped once a row is SENT, FAILED or CANCELLED.
  - An index that finds rows due for sending quickly.
- `app/services/invites.py`:
  - Creating an invite. Inviting an existing user gives 409. Re-inviting revokes the old link and cancels its email. A pending invite at another facility gives 409, unless it has expired.
  - Token lookup: `INVITE_INVALID` or `INVITE_EXPIRED`.
  - Accepting: single use, the full name is required if the invite has none, and the email can't already be taken.
- `app/services/email/`:
  - `sender.py`: `ResendSender`, a thin adapter over the **official Resend Python SDK** (`resend.Emails.send_async`, with `idempotency_key` = outbox row id). It only translates the SDK's result or exception into sent / retry / fatal. 5xx, 409, 429 and network errors are retried, honouring `Retry-After`. 400, 401, 403, 404 and 422 are fatal. The API key is scrubbed from errors.
  - `backoff.py`: 30 s × 2ⁿ, half fixed and half random, capped at 1 h, at most 10 attempts.
  - `outbox.py`: claims due rows with `FOR UPDATE SKIP LOCKED`, recovers rows stuck in SENDING after 5 min, cancels email for invites that were accepted, revoked or expired, and wipes secrets.
  - `templates.py`: HTML and text email.
  - `dispatch.py`: the sender, the post-request kick, and the worker.
- Endpoints:
  - `POST /users/invite`
  - `GET /auth/invites/{token}`
  - `POST /auth/accept-invite`
  - `GET /users/invites/{id}`: invite status plus delivery status, never the token.
- `app/core/crypto.py`: Fernet encryption at rest, using `APP_ENCRYPTION_KEY`, or a key derived from `JWT_SECRET` in development.
- `app/core/logging.py`: invite tokens are redacted from uvicorn access logs, and `app.*` INFO logs go to stderr.
- APScheduler in the app lifespan, switched on and off by `ENABLE_SCHEDULER`.
- New settings: `RESEND_API_KEY`, `RESEND_BASE_URL`, `EMAIL_FROM`, `FRONTEND_URL`, `INVITE_TTL_HOURS`, `APP_ENCRYPTION_KEY`. All are added to `render.yaml`.
- The temporary-password invite was removed, including `generate_temporary_password`.

**Spec:**
- BE-API-05 rewritten, and BE-API-05a/b/c added.
- BE-DM-15 (`invitation`) and BE-DM-16 (`email_outbox`).
- New BE-MAIL-01…08 section.
- Error codes `INVITE_INVALID` and `INVITE_EXPIRED`.

**Password policy (BE-AUTH-01):** 8+ characters with an uppercase letter, a lowercase letter, a number and a special character, on register and accept-invite (not login). One shared `NewPassword` type in `app/schemas/auth.py`. 422 messages list what's missing, e.g. "Password needs an uppercase letter and a number". Tests: `tests/auth/test_password_policy.py`.

**Regressions fixed (found live):**
- A second app instance without `RESEND_API_KEY` kept pushing due emails a minute into the future, starving the instance that could send them. Unconfigured workers now leave rows untouched (BE-MAIL-05 updated).
- `app.*` INFO logs were dropped under uvicorn because no handler was attached. That included the item-level count entry BE-RULE-02 requires. Fixed.

**Verified live:**
- An invite returned an empty 200 with `Location`.
- A stand-in Resend failed twice with 503. The invite was delivered on attempt 3, and all 3 calls carried **one** idempotency key.
- Two concurrent workers on 8 queued emails claimed 4 each, with **0 duplicates**, and every payload was wiped.
- `GET /auth/invites/<token>` was logged as `/auth/invites/[redacted]`.

**Open:**
- No Resend domain is verified yet. Until there is one, `onboarding@resend.dev` only delivers to the Resend account owner's address.
- The frontend needs the `/invite/accept?token=…` page.

## Invite links (replaces Phase 2b email sending) ✅

- `POST /users/invite` `{email, role: logger | viewer, full_name?}` → **201** with the invite, its `link` (`{FRONTEND_URL}/invite/accept?token=…`) and a recipient-only `mailto` (`mailto:<invitee>`). The frontend writes the subject and body, appends them to `mailto`, and opens the admin's mail app.
- Admins are not invited. Promoting someone to admin will come with user management.
- **Unchanged:** the invitation table (hashed token, 7-day single-use link, re-invite revokes the old one), `GET /auth/invites/{token}`, `POST /auth/accept-invite`, and token redaction in access logs.
- **Removed:**
  - the email outbox (migration `0007` drops `email_outbox`), its worker and scheduler job;
  - the Resend sender and the `resend` dependency, the backoff module, the email template;
  - the `tests/mail/` folder;
  - the `RESEND_API_KEY`, `RESEND_BASE_URL` and `EMAIL_FROM` settings.
- **Password reset:** none for now; planned separately.

## Phase 3: Offline sync ✅

**Built:**
- **`POST /sync/push` `{device_id, events ≤ 200}`** (admins and loggers):
  - Each event is **validated on its own**. A malformed one comes back `REJECTED / VALIDATION_ERROR`: it isn't stored, its id is echoed when readable, and it never blocks the rest.
  - Valid events go through `apply_event` in `occurred_at` order, each committed on its own. Results come back in input order.
  - `device_id` is stamped onto events that don't have their own.
  - Events are recorded against the authenticated pushing user (BE-AUTH-04). A deactivated user gets 401.
  - **No `server_cursor`** in the response (decision 3).
  - `/events/bulk` now shares this code path (`app/services/sync.py::apply_batch`).
- **`GET /sync/pull?since=`** (all roles):
  - Returns items, departments, suppliers, batches and stock events (accepted and rejected), at most 1,000 rows per page.
  - On the first pull, only the last 90 days of events, and that window holds across all its pages.
  - The last page adds `stock_snapshot` (per item), `batch_snapshot` (batches with non-zero stock) and `recommendations` (`[]` until Phase 6).
- **The pull cursor never misses a row** (decision 1):
  - Every synced row stores `sync_xid`, the id of the transaction that wrote it. The opaque cursor stores the Postgres snapshot and the sequence high-water mark of the previous pull.
  - The next pull returns rows above the high-water mark, plus rows whose transaction wasn't visible in that snapshot. So rows committed out of order are delivered once, never skipped, never duplicated.
  - A test-harness detail: rows written by the *current* transaction are left out of the "in flight" branch, since the pull can already see them.
- **Late events (BE-RULE-07):**
  - Every event is now validated against stock **as of its `occurred_at`**. Batches received after that time can't be used.
  - After saving, the batch's running balance is checked from the event's time on, or from the original event's time for a reversal. If it goes below zero, a `STOCK_CONFLICT` alert is raised.
  - There's one unread alert per item (partial unique index plus upsert). A new conflict refreshes that alert's message.
- **Clock skew (BE-SYNC-06):** an `occurred_at` more than 5 minutes in the future is replaced with server time (`occurred_at = recorded_at`), and `clock_skew = true` is stored and returned. This applies to every path.
- **Alerts:**
  - The `alert` table (BE-DM-11). `connection_id` gets its foreign key in Phase 8.
  - `GET /alerts` (filters `is_read`, `type`; newest first; paginated) and `PATCH /alerts/{id}` (`is_read`), both admin-only (decision 4).
- Migration `0004_sync`:
  - `sync_xid` columns with indexes, and updated sync triggers.
  - `(facility_id, sync_seq)` indexes.
  - `stock_event.clock_skew`.
  - The `alert` table.

**Spec:**
- BE-SYNC-01, 02 and 06 rewritten.
- BE-RULE-07 now validates as of `occurred_at` and raises the conflict alert.
- BE-AUTH-04 clarified.
- BE-DM-07 gains `clock_skew`.
- BE-API-11 uses per-event validation.
- New endpoints BE-API-37/38.

**Verified live:**
- **Out-of-order commit.** Transaction A took sequence 26 and B a higher one. B committed first, and a pull ran while A was still open. That pull returned only B. The next pull returned A, and the one after returned nothing.
- Migration 0004 downgrades and upgrades cleanly.

## Phase 4: Analytics views and API ✅

**Plan (all built):**
- **Migration `0008_analytics`** (after `0007_invite_links`). Every view reads `ledger_effective_event` (ACCEPTED, reversals netted out), and every date is an Africa/Lagos date:
  - `vw_event_valued` (BE-VIEW-01), the base: event fields, item name and category, department name, batch expiry and unit cost, `value_kobo` = quantity × batch unit cost, `signed_qty`, `lagos_date`.
  - `vw_spend_monthly` (BE-VIEW-03): item × department × month, with spend, usage and waste quantities and values.
  - `vw_waste_detail` (BE-VIEW-04): one row per WASTE event, with value and `weight_grams`.
  - `vw_usage_weekly` (BE-VIEW-05): item × Monday-start week, **dense** (zero weeks included) from the item's first event to the current week, because forecasting needs the zeros.
  - `vw_weekly_use_projection` (new helper view): the weekly use that expiry risk projects with. Until Phase 6 it is the **average weekly usage of the last 8 complete weeks**. Phase 6 replaces only this view (same columns) to read the forecast.
  - `vw_expiry_risk` (BE-VIEW-06): batches with stock and an expiry date. Projected use is consumed in FEFO order across the item's batches, with a window-function form of the FEFO recurrence. Expired-on-shelf stock (BE-RULE-09) is fully at risk.
  - `vw_stockouts` (BE-VIEW-07): one row per item-day per BE-RULE-10 (a USAGE rejected with `INSUFFICIENT_STOCK`, or an outflow that leaves the item's running on-hand ≤ 0).
  - `vw_item_stock` (new helper view): one row per item with on-hand and `reorder_level`, so DA-MET-07 can be computed from views alone (the analyst can't read `item`).
  - `vw_facility_quarterly` (BE-VIEW-09): category × department × quarter, `year_quarter` like `"2020 Q2"`, plus `facility.system_code`.
  - `vw_recommendations` (BE-VIEW-08) waits for Phase 6, which creates its table.
  - An index on `stock_event (facility_id, Lagos date)` so period filters are index range scans. Check `EXPLAIN` at volume.
- **`analyst_ro`** (`app/services/analyst_role.py`, called by the migration): created only when `ANALYST_DB_PASSWORD` is set. It gets LOGIN, `default_transaction_read_only`, CONNECT and schema USAGE, and SELECT on every `vw_*` view, with no grants on the base tables. A database user without CREATEROLE logs a warning, and the migration carries on. The same function can be re-run by later migrations that add views.
- **API** (`app/services/analytics.py` queries the views only, `app/api/v1/analytics.py`), all roles, tenant-scoped:
  - `GET /analytics/summary?from=&to=` (BE-API-20)
  - `GET /analytics/waste?from=&to=&group_by=item|category|department|reason|month` (BE-API-21)
  - `GET /analytics/trend?from=&to=&interval=week|month` (BE-API-22), with zero rows for empty periods
  - `GET /analytics/expiry-risk?days=30|60|90` (BE-API-23)
  - `GET /config/dashboard` (BE-API-31)
  - `from > to`, or a value outside the enums, returns 422 `VALIDATION_ERROR`.
- **Tests** (`tests/analytics/`): each DA-MET formula with hand-computed numbers, reversals netted out, the 23:30 UTC Lagos-day boundary, tenancy, empty periods return zeros, BE-AC-03, BE-AC-05, BE-RULE-09/10, the FEFO projection, and the analyst role (it can read the views, and gets a permission error on the base tables).

**Built:**
- Migration `0008_analytics` (revises `0007_invite_links`): the views above plus `ix_event_facility_lagos_date` on `stock_event (facility_id, (occurred_at AT TIME ZONE 'Africa/Lagos')::date)`. It downgrades and upgrades cleanly. The downgrade leaves the `analyst_ro` role in place, because roles are cluster-wide.
- `app/services/analyst_role.py`: `provision_analyst_role(conn, password)`.
  - The password is sent as a bound parameter and quoted by the server (`quote_literal`), never spliced into SQL text.
  - On an existing role, it updates the password, the read-only default and the grants.
  - Each optional step that fails on privileges logs a warning and carries on.
- `app/services/analytics.py` (views only) and `app/api/v1/analytics.py`, with response models in `app/schemas/analytics.py`:
  - `GET /analytics/summary`, `/analytics/waste`, `/analytics/trend` and `/analytics/expiry-risk`.
  - `GET /config/dashboard`: `{embed_url}`, or null when it isn't set.
- Spec: BE-API-20…23 and 31 response details; BE-VIEW intro (`analyst_ro`); BE-VIEW-01/03/05/06/07/09 clarified; new BE-VIEW-10 `vw_weekly_use_projection` and BE-VIEW-11 `vw_item_stock`.

**Decisions:**
- `waste_rate` is a fraction from 0 to 1. `usage_value_kobo` is also returned, so the rate can be checked.
- Near expiry and below reorder are current figures, not figures for the period.
- Inactive items are never "below reorder".
- `vw_expiry_risk` leaves out batches without an expiry date.
- Projected use is rounded down to whole units: floor(weekly use × days ÷ 7). Expiry on today counts as 0 days of use.
- The interim weekly use always divides by 8, even for items newer than 8 weeks.
- Stockouts use the item's running on-hand across all batches, in `(occurred_at, sync_seq, id)` order. Only an outflow (`signed_qty` < 0) can "reach" zero.
- A stockout day is credited to the department of the day's first triggering event, so department totals add up to M4.
- `vw_facility_quarterly` names its money columns `waste_value_kobo` and `spend_kobo`.
- The analytics endpoints aren't paginated. They return bounded report rows, and a trend is capped at 1,000 periods.
- `days` defaults to 30.

**Regressions fixed:**
- `/analytics/trend` returned a 500 for months near the end of the calendar (December 9999 overflowed Python `date`), and would build unbounded series for huge ranges. It now stops at the calendar end and refuses more than 1,000 periods with a 422.

**Performance (156k events, 50 items, 4,600 batches, local PG 18):**
- Period queries (spend, usage, waste, trend over 7 years weekly) use the new index: 5–55 ms.
- The snapshot views take about 0.3–0.8 s each:
  - stockouts, which need the full running balance;
  - `vw_stock_on_hand`-based `vw_item_stock` and `vw_expiry_risk`, which derive on-hand per batch;
  - `vw_facility_quarterly`.
- `/analytics/summary` is about 1–1.5 s at this volume. An index for the stockout window ordering was tried, and the planner ignored it.
- If the seeded volume makes this too slow, materialise the snapshot views after the nightly AI job.

**Verified live:**
- `alembic upgrade` with `ANALYST_DB_PASSWORD` set created `analyst_ro`.
- A real login as `analyst_ro` read `vw_event_valued`, got `permission denied` on `stock_event` and `item`, and showed `default_transaction_read_only = on`.
- The role was then removed again.

**Phase 6 follow-ups:**
- `CREATE OR REPLACE VIEW vw_weekly_use_projection` to read the forecast. Keep the columns `facility_id, item_id, item_name, weekly_use, method`, and fall back to the 8-week average for items without a forecast.
- Add `vw_recommendations` (BE-VIEW-08), then re-run `provision_analyst_role` in that migration so `analyst_ro` can read the new view.

## Phase 5: Seed generator ✅

**Command:**

```bash
uv run python -m app.seed.cli --seed 42 [--reset] [--from 2018-01-01 --to 2024-12-31] [--items N] [--params DIR]
```

- It uses `DATABASE_URL`.
- It refuses to run while the demo facility exists, unless `--reset` is given.
- It prints a summary: events by type, rejections, plan-vs-ledger mismatches, stockouts, expiry rates, other waste, the story checks and the timing.

**Built (`app/seed/`):**
- **`params/`:** placeholder `item_parameters.csv` and `region_drivers.csv`, with a README for every column.
  - `item_parameters.csv` has 59 items across all 5 categories and 5 driver groups.
  - `region_drivers.csv` covers 2018 Q1–2024 Q4, with a `pandemic_phase` column so the official phase dates come from the data file.
  - The analyst's real files replace these with no code change.
- **`params.py`:** loader.
  - Checks columns and the DA-SYN-04/06 ranges, and gives errors naming the file, row and column.
  - Converts NGN to kobo.
  - Rescales drivers so their 2019 average is 1.0.
  - Derives each item's home department: the only department using it, otherwise Pharmacy.
- **`simulation.py`:** a pure, per-item discrete-event simulation, one `random.Random` demand stream and one ordering stream per (seed, item).
  - Usage: base × quarterly driver, with DA-SYN-04 noise (Poisson for slow movers).
  - Weekly review: last 4 weeks' usage, 2 weeks of safety stock, 4 weeks of cover, over-ordered by 20–50%.
  - Lead time: jittered, clamped to 3–30 days, ×1.5 in Acute.
  - Expired batches are written off every Monday. Other waste runs at 2–4% of usage.
  - The model mirrors the ledger's FEFO and expired-stock rules, so every planned event carries the status the ledger must give it.
  - **DA-SYN-08 calibration:** a bisection over the full timeline finds the share of short-dated deliveries, separately for Theatre and everything else.
- **`generator.py`:**
  - Creates the facility (NGA-R01), 5 departments, 3 suppliers, 3 users and the items, all with uuid5 ids from the seed.
  - Applies the plan through `apply_event` (source `IMPORT`, shared `BalanceCache`, `known_new=True`, `lock=False`), then **commits once**.
  - Reports any plan-vs-ledger mismatch.
  - `reset_demo()` deletes only the demo facility's rows in one transaction. It disables and re-enables `trg_stock_event_immutable`, and builds two transient helper indexes, dropped before the commit.
- **`validation.py`:** SQL checks over `ledger_effective_event`:
  - expiry rates for drugs and Theatre (DA-SYN-08, ±2 points);
  - the other-waste rate (DA-SYN-09);
  - BE-RULE-10 stockout item-days and negative batch balances;
  - the three planted stories.
- **`cli.py`:** arguments, the guard, the reset and the summary.

**How the stories are planted (BE-SEED-05):**
- **Acute respiratory stockouts:** the quarterly surge in demand, plus suppliers rationing respiratory and ICU deliveries to 30–60% during Acute. Each shortfall is logged as a USAGE attempt the ledger rejects with `INSUFFICIENT_STOCK`.
- **Recovery expiry pile-up:** after an item first runs out in Acute, it is panic-bought at 2× and the store reorders at twice its usual level. Panic stock is dated to last 0.9–1.15× the weeks the hoard would take to use at surge usage, so it is stranded when usage falls in Recovery. Stock-ins carry the note "Emergency purchase (panic buying)".
- **Theatre surge:** the theatre driver dips in Acute and rises above 1.0 in Recovery.

**Decisions:**
- Seeded events use `source = IMPORT` and `client_device_id = seed-<seed>`. Stock-ins are logged by the demo admin, and usage and waste by the demo logger.
- The phase dates are in the drivers file. Placeholders: Pre-Pandemic to 2019 Q4, Acute 2020 Q1–2021 Q2, Recovery 2021 Q3–2022 Q4, Post-Pandemic from 2023 Q1.
- Stdlib `random`, not numpy, so there's no new dependency.
- Batch ids come from the ledger (`uuid4`) and are not deterministic. Batch numbers, event ids and every value are.
- `--items N` picks items round-robin across driver groups.
- No migration.

**Full run (seed 42, 2018-01-01 to 2024-12-31, 59 items, local Postgres 18):**
- **Time:** **5 min 5 s** (simulate and calibrate 14.7 s, ledger 286 s).
- **Events accepted:** STOCK_IN 3,018; USAGE 60,149; WASTE 14,912.
- **Rejected:** 493, all `INSUFFICIENT_STOCK`. **0** plan-vs-ledger mismatches.
- **Stockouts:** 589 item-days (BE-RULE-10).
- **Expiry:** drugs **8.5%**, Theatre **13.0%**. Other waste is 3.1% of usage.
- **Stories:**
  - Respiratory stockouts: 0.55/week in Acute (43 days) against 0.26 Pre-Pandemic.
  - Respiratory and ICU expiry: ₦1.15M/quarter in Recovery (₦3.09M from panic batches), against ₦0.54M Acute and ₦0.63M Pre-Pandemic.
  - Theatre usage: 408/week in Recovery, against 319 Pre-Pandemic and 203 Acute.

**Regressions fixed:**
- **Reset scanned `stock_event` once per deleted row.** The `reverses_event_id` and `batch_id` foreign keys only have partial indexes, and a 78k-event reset ran for minutes. Fixed with transient indexes inside the reset transaction: 78k events now delete in about 1.4 s. Test: `test_regression_reset_does_not_scan_stock_event_once_per_deleted_row`.
- A row-number attribute in the param loader shadowed a method. It was caught by the tests before any commit.

**Open:**
- About half of the ledger time is `BalanceCache` re-scanning each item's history for every event (O(n) per event). A cache that keeps running totals would cut the full run to about 2 minutes. Not done.
- A real migration adding plain indexes on `stock_event(reverses_event_id)` and `(batch_id)` would also speed up reversals.

## Phase 6: AI job ✅

**Spec coverage:** BE-AI-01…07, BE-API-24…27, BE-DM-09/10, BE-VIEW-08, BE-VIEW-10 (now reads the forecast), gap G4, BE-AC-06 (small hand-built version; the seeded run is Phase 9).

**Decisions (the recommended options, accepted):**
1. **Views:** Phase 4 already built `vw_usage_weekly` and `vw_expiry_risk`. This phase adds `vw_recommendations` and points `vw_weekly_use_projection` at the forecast.
2. **Forecast method:** under 8 complete weeks, a 4-week moving average. Otherwise simple exponential smoothing with alpha fitted per item (grid search on one-step-ahead error); Holt's method (adds a trend) through `AI_FORECAST_METHOD=holt`. The analyst's DA-MOD choice becomes a config change.
3. **Which stock counts:** reorder and overstock use **in-date** on-hand; expiry risk includes expired stock (BE-RULE-09). Safety stock uses the standard deviation of the **last 26 complete weeks**. Reorder and overstock are skipped for items with **fewer than 4 weeks** of history.
4. **After Done or Dismiss:** the same (type, item, department) is not recommended again for **7 days**.
5. **Waste spike after flat weeks:** when the previous 8 weeks have no spread (std dev 0), any week of ₦5,000 or more above their mean is an anomaly.
6. **New endpoint `GET /ai/jobs/{id}`** for the "Re-analyse" progress display.
7. **Gemini:** model from `GEMINI_MODEL`; at most `GEMINI_MAX_CALLS_PER_RUN` (20) calls per run, spaced `GEMINI_MIN_INTERVAL_SECONDS` apart, 10 s timeout each; without a key, template text. A reply is thrown away (template used) when it is not valid JSON, too long, or contains a number that is not in the evidence.

**How the job runs (one facility):**
1. `as_of` = `AI_AS_OF_DATE` if set, else today (Lagos). Complete weeks are the Monday-start Lagos weeks before the week of `as_of`.
2. Weekly usage per active item from `vw_usage_weekly`; batch on-hand as of `as_of` from `ledger_effective_event`; weekly waste value per item × department from `vw_waste_detail`.
3. Forecast 8 weeks per item (weeks starting at the `as_of` week). Stored in `forecast`, replacing the previous run.
4. Weekly forecast `f` = the 8-week mean rounded to 2 decimals. The same `f` feeds reorder, overstock and expiry risk, and the view.
5. Rules (pure functions in `app/services/ai/rules.py`):
   - **REORDER:** safety = ⌈1.65 × sd × √(L/7)⌉; reorder point = ⌈f × L/7 + safety⌉; if on-hand ≤ reorder point, order ⌈f × (L/7 + 4) + safety − on-hand⌉ rounded up to the pack size. No saving.
   - **EXPIRY_RISK:** FEFO allocation of ⌊f × days to expiry ÷ 7⌋, exactly as `vw_expiry_risk`; one recommendation per item when the item's at-risk value ≥ ₦10,000; saving = at-risk value.
   - **OVERSTOCK:** in-date on-hand > 12 × f; excess = on-hand − ⌈8f⌉, taken from the batches that would be used last; saving = its value.
   - **WASTE_ANOMALY:** last complete week vs the previous 8 (sample std dev); z ≥ 2 and ≥ ₦5,000; saving = this week − mean.
6. **De-duplication:** one OPEN per (type, item, department), enforced by a unique index; an existing one gets new evidence. Open recommendations whose condition has cleared stay open until a person marks them.
7. **Explanations:** new recommendations and ones whose evidence changed, biggest saving first, within the call cap. Template text is written first, so a model failure never leaves a recommendation without text.

**Built:**
- Migration `0009_ai`: tables `forecast`, `recommendation` (adds `resolved_at`, `resolved_by`), `ai_job` (G4; one RUNNING per facility); views `vw_recommendations`, new `vw_weekly_use_projection`; re-runs the analyst grants.
- `app/services/ai/`: `forecast.py`, `rules.py`, `explain.py`, `job.py`.
- API: `GET /forecasts?item_id=`, `GET /recommendations?status=&type=`, `PATCH /recommendations/{id}`, `POST /ai/run`, `GET /ai/jobs/{id}`.
- Nightly cron at 02:00 Lagos; `python -m app.jobs ai-run [--as-of YYYY-MM-DD]`.
- Sync pull's last page sends the facility's OPEN recommendations.
- Dependency: `google-genai` (no statsmodels: the smoothing is a few lines of Python).

**Tests (`tests/ai/`):** forecast methods; each rule with hand-computed numbers; explanation guard and cap with a fake model; job (writes, de-duplication, cooldown, tenancy, as-of, job record, consistency with `vw_expiry_risk`); API (run, poll, list, PATCH, permissions, tenancy); sync; BE-AC-06 on a small history.

## Phase 7: File import ✅

Built ahead of Phases 4–6 because it only needs the ledger.

**Flow:**
1. `POST /imports`: upload a file (multipart). The response gives the columns, the first 20 rows and a suggested mapping.
2. `POST /imports/{id}/preview` with a `column_mapping`: an **exact dry run** of every row, rolled back. Returns totals, the first 50 row results and the "will create" lists.
3. `POST /imports/{id}/commit`.
4. `GET /imports/{id}`: reopen the report.

**Built (`app/services/imports/`):**
- **`reader.py`:**
  - CSV through Python's `csv` module: UTF-8 with or without a byte-order mark, or Latin-1, separated by comma, semicolon or tab.
  - Spreadsheets through **python-calamine**: `.xlsx`, `.xls`, `.xlsb`, `.ods`, first sheet with data.
  - Header detection within the first 10 rows, so title rows are skipped.
  - Limits: 5 MB and 10,000 data rows.
  - Row numbers match the spreadsheet.
- **`mapping.py` + `synonyms.py`:**
  - The mapping is `{columns, fixed}`, with required fields and a fixed value allowed for event type, category, unit, departments, supplier and reason.
  - Problems come back as `IMPORT_MAPPING_INVALID`, listing each one.
  - Header suggestion: exact names first, then headers *containing* a keyword ("Drug/Item Description", "Ward/Unit"), with specific fields matched first.
  - Everyday wording is understood (Received / Issued / Expired / Transferred…).
- **`rows.py`:**
  - Whole-number quantities, with clear messages for anything ≤ 0. A count of 0 is allowed.
  - Day-first dates, and ISO dates and times; a date-only row is placed at 00:00 Lagos time.
  - ₦ amounts converted to kobo.
  - Transfers need two different departments (`to_department_name`). Reversals are refused.
  - A batch number is generated for stock-in rows without one (`IMPORT-<expiry|NOEXP>-<kobo>`).
  - A spreadsheet batch number stored as a number is kept as-is, with a `BATCH_NUMBER_NUMERIC` warning.
  - Same-day rows go deliveries first, then outflows, then counts.
- **`runner.py`:**
  - Matches item, department and supplier names ignoring case, creating any that are missing.
  - Gives each row a stable id: `uuid5(facility, file hash, row)`.
  - Looks up already-imported rows **in one query**.
  - Sends rows oldest first through `apply_event(source=IMPORT)`, commits in chunks of 500, and explains when only expired stock blocked a usage.
- **Ledger additions:**
  - `BalanceCache`: each item's history is loaded once per import, so imports no longer re-add the history in the database for every row. The stock rules stay in the handlers. `tests/ledger/test_balance_cache.py` checks the results are identical to the normal database path.
  - `known_new` (skip the per-row duplicate lookup) and `lock` (off for preview dry runs).
  - Expiry checks now use the event's own date (regressions).
- **`import_job`** (migration `0005`): file bytes and hash (G3), mapping, status, totals (`rows_duplicate`, `rows_warned`), and errors/warnings with row number, code, message and the row's original values. The file is cleared once the import completes. A failed commit can be retried.

**Performance (10,000 rows, local Postgres):** preview 25.8 s, commit 34.2 s, re-import 0.7 s. Before the balance cache, it was still running after 10 minutes.

**Verified with a real-looking export** (`mock_hospital_stock_export.csv`, 341 rows):
- The suggestion mapped 12 of 12 columns.
- 335 rows imported and 6 rejected, each with a clear reason: a negative quantity, an over-draw, waste with no reason, a drug delivery with no expiry, and two usages blocked by expired insulin.
- Re-importing gave 341 duplicates and 0 new rows.

**Not done:** DuckDB as the reader was considered and set aside, and the reader is unchanged.

## Phase 8: Direct database link ✅

**Flow:**
1. `POST /connections/test`: checks the address, connects (10 s timeout) and proves the account is read-only.
2. `POST /connections/preview`: the table's columns, 20 rows, its primary key and a suggested mapping.
3. `POST /connections`: saves the link. It re-tests first; the password is encrypted and never returned.
4. The scheduler (every 5 min) or `POST /connections/{id}/sync` runs a **sync**. It reads changed rows, passes them through Phase 7's mapping and row checks and the fast import runner (`source = DB_SYNC`), and only moves the stored cursor when the run succeeds.

**Built (`app/services/connections/`):**
- **`base.py`:** the `SourceAdapter` interface (strategy pattern) and `ConnectionParams` (password excluded from reprs).
- **`postgres.py`:** psycopg 3 async.
  - Read-only proof: refuses superusers, roles that can create roles or databases, and any account with INSERT, UPDATE, DELETE or TRUNCATE on a table.
  - Every session uses `default_transaction_read_only`, `SET TRANSACTION READ ONLY` and a statement timeout.
  - Table and column names come only from the catalogue and are quoted.
- **`mysql.py`:** PyMySQL in a worker thread. `SHOW GRANTS` parsing, `START TRANSACTION READ ONLY`, backtick quoting. It's unit-tested with a fake driver; there's no MySQL server locally.
- **No address guard yet (SSRF protection deferred):** any host can be linked. See open risks.
- **`service.py`:** the adapter registry, test (raises `NOT_READ_ONLY`), and preview.
- **`sync.py`:**
  - The keyset cursor is `(cursor value, key)`, so rows sharing an `updated_at` aren't skipped.
  - Timestamp cursors re-read the last 10 minutes, to catch rows the source committed late.
  - Only rows from the 12 months before the link was created are imported, **on every sync**.
  - Event id = `uuid5(connection, key)`. Rows edited in the source count as duplicates.
  - Up to 5,000 rows per run.
  - One `RUNNING` run per connection (unique index); a run left `RUNNING` for over 1 hour is closed.
  - 3 failures in a row → `FAILING`, plus one `CONNECTION_FAILING` alert. The next success sets the status back to `ACTIVE` and marks the alert read.
- **`app/jobs.py`:** `python -m app.jobs connections-sync`, for a Render Cron Job (free web services sleep).
- **Migration `0006`:** `db_connection` (with `key_columns`, `last_cursor`), `sync_run` (with `trigger`, `rows_duplicate`), the alert → connection foreign key, and one unread alert per connection.
- **Crypto:** `CONNECTION_ENCRYPTION_KEY` key ring. It also reads values made with the app key or the derived key, so setting a key later never strands saved passwords.
- **Reuse:** the import runner now takes `event_id_for`, `note_for` and `source`. Database rows get JSON-safe values (`Decimal`, `UUID`, bytes). The numeric-batch warning applies to spreadsheets only.

**Decisions:**
- PyMySQL.
- **SSRF protection deferred:** an allow-list guard was built, then removed at the user's request so any host can connect. It will be added back later.
- Primary key detected automatically, with a choice of key columns when the table has none (G7).
- `(cursor, key)` cursor with the 10-minute re-read.
- Edits in the source are not copied.
- Credentials can be changed through PATCH, re-tested first.
- `FAILING` connections keep retrying and recover on success.

**Regressions fixed:**
- Runner: a loop variable named `source` shadowed the new `source` parameter, so any run that created an item stored a row object as the event source.
- Alert upsert: its condition didn't match the partial index's predicate.
- **The 12-month window leaked:** it only applied to the first sync, so old rows touched later were imported. Found in the live check.

**Verified live (through the API on a running server):**
- **Test:** a read-only account OK, a writer `NOT_READ_ONLY`.
- **Preview and create:** the password never appears in a response.
- **Sync 1:** 9 rows imported.
- **Sync 2:** the new row imported, the re-read rows counted as duplicates, and the 700-day-old row never imported.
- **Stock and safety:** stock was correct, an overlapping sync got 409, and the password appeared 0 times in the server log.

**Local testing note:** local Postgres trusts `localhost` (any password works), so failure tests turn the role's login off instead of changing its password.

## Admin gaps: facility details, user management, invite list ✅

**Why:** the admin screens need to show and edit the facility, list and manage users (the only way to promote someone to admin, since invites are logger/viewer only), and list invites. Password reset stays out for now.

**Spec additions (BE-API):**
- **BE-API-40** `GET /facility` (all roles) and `PATCH /facility` (admin): name, state, lga, system_code. Timezone and currency stay fixed (Africa/Lagos, NGN).
- **BE-API-41** `GET /users` (admin): the facility's users, active and inactive, by name; filters `role`, `is_active`; paginated.
- **BE-API-42** `PATCH /users/{id}` (admin): `role` (admin, logger, viewer) and/or `is_active`. A change that would leave the facility without an active admin is refused with 409 **`LAST_ADMIN`** (new error code). The facility's active admins are locked while checking, so two admins cannot demote each other at the same moment. A deactivated user's tokens stop working at once and they cannot log in.
- **BE-API-43** `GET /users/invites` (admin): invitations newest first with their status (PENDING, ACCEPTED, EXPIRED, REVOKED), `?status=` filter, paginated. Never includes the link or token.

**Tests first (`tests/admin/`):** facility read/update, validation, permissions, tenancy; user list, filters, paging; role changes, promotion to admin, deactivation and reactivation (tokens and login), the last-admin guard (self-demotion, self-deactivation, two admins); invite list statuses, filter, paging, tenancy, permissions, no tokens.

## Phase 9: Acceptance pass ✅

**Seeded up to yesterday (BE-SEED-02):** `--to` defaults to yesterday (Lagos) and cannot be later: events are stamped during the day (up to 16:00), so seeding today could create future events, which the ledger would re-stamp. Quarters after the drivers file's last one (2024 Q4, where the official data ends) reuse that quarter's drivers and phase; calibration still uses the file's own period. Full run (seed 42, 2018-01-01 to 2026-11-30): about 99,000 events, 0 mismatches, drug expiry 8.4%, Theatre 12.9%, all three stories, 8 minutes. `AI_AS_OF_DATE` is no longer needed for the demo.

**Gemini:** the default model is now `gemini-3.5-flash-lite`. `gemini-2.5-flash` is closed to new API keys, and the larger 3.x flash models were overloaded or timing out at test time. The request no longer sends `thinking_budget=0`, which current models refuse (regression test `test_regression_gemini_request_has_no_thinking_budget`).

**Acceptance criteria and their tests:**

| AC | Unit / integration test | End-to-end (`scripts/e2e.py`) |
|---|---|---|
| 01 | `tests/ledger/test_idempotency.py` | ✅ |
| 02 | `tests/ledger/test_usage_waste.py` | ✅ |
| 03 | `tests/analytics/test_views.py` | ✅ every seeded waste event |
| 04 | `tests/sync/test_push.py` | ✅ |
| 05 | `tests/analytics/test_summary_api.py` | ✅ against the raw ledger |
| 06 | `tests/ai/test_job.py` (small history) | ✅ seeded data, live Gemini |
| 07 | `tests/acceptance/test_be_ac_07_viewer_writes.py` (every write route, read from the app) | ✅ |
| 08 | `tests/imports/test_commit.py` | ✅ |
| 09 | `tests/connections/test_connections_api.py` | ✅ |
| 10 | `tests/connections/test_sync.py` | ✅ |
| 11 | `tests/connections/test_secrets.py` | ✅ responses and server log |

**End-to-end script:** `uv run python scripts/e2e.py --base-url … --db-url … [--server-log …]` against a running server on a seeded database. It starts from login and covers registration, facility details, invites, users and roles, the catalogue, every event type and rule, offline sync, file import, the database link, analytics, the analyst role, the AI job with Gemini, alerts, health and secrets. Last run: **93/93 passed** (Phase 6 + admin gaps + Phase 9 combined).

## Open spec gaps

| ID | Gap | Proposal | Needed in |
|---|---|---|---|
| G1 | Where STOCK_CONFLICT is stored | ✅ Resolved: `alert` table (BE-DM-11) | Phase 3 |
| G2 | How an invited user gets a password | ✅ Resolved: one-time temporary password (BE-API-05) | Phase 1 |
| G5 | COUNT_ADJUST without a batch, and a zero difference | ✅ Resolved: item-level counts, zero stored as quantity 0 (BE-RULE-02) | Phase 2 |
| G3 | `import_job` has no `file_hash` | ✅ Resolved: `import_job.file_hash` (BE-DM-08) | Phase 7 |
| G4 | `/ai/run` returns `job_id` but there is no job table | ✅ Resolved: `ai_job` table (BE-DM-17) and `GET /ai/jobs/{id}` (BE-API-39) | Phase 6 |
| G6 | `clock_skew` flag not in BE-DM-07 | ✅ Resolved: `stock_event.clock_skew` (BE-DM-07, BE-SYNC-06) | Phase 3 |
| G7 | `db_connection` has no source primary-key field | ✅ Resolved: `key_columns` (primary key detected, composite keys allowed, chosen when the table has none) | Phase 8 |

## Known risks and notes

- **Render free tier:**
  - Web services sleep when idle, so the in-process jobs (nightly AI run, DB-link syncs) won't fire while it's asleep. For the demo, wake the service and trigger `POST /ai/run`.
  - Free Postgres expires after 30 days.
- **Postgres versions:** local is 18, while Render and Docker use 16. Run the suite against 16 before deploying.
- **Blueprint not yet deployed:** the first Render deploy is still unverified. Secrets to set in the dashboard: `CORS_ORIGINS`, `GEMINI_API_KEY`, `DASHBOARD_EMBED_URL`, `ANALYST_DB_PASSWORD`, `CONNECTION_ENCRYPTION_KEY`.
- **No CI yet:** tests run locally only. Optional: a GitHub Actions workflow with a Postgres service.
- **SSRF (open, deferred):** the database link connects to any host an admin enters, including internal addresses and Vastum's own database server. Add an address guard (refuse internal addresses after DNS resolution; always refuse Vastum's own database) before real hospitals use it.
- **Demo date:** ✅ resolved: the seed runs up to yesterday, so analytics and the AI both work as of today. Re-seed (`--reset`) before a demo to bring the data up to date.
- **Gemini key:** never commit it; set `GEMINI_API_KEY` in Render's dashboard. The key used in development was shared in chat, so rotate it before going live.
- **Inputs from the data analyst:** DA-MOD forecast settings (Phase 6), DA-SYN parameter files (Phase 5, placeholders until then), and the dashboard embed URL (Phase 4).
