# Functional Spec — Backend

Nov 29, 2026 · @Kamadeen Baiyewu Olumuyiwa

The backend is the source of truth: it stores every stock event, derives stock and cost, serves the API and sync endpoints, exposes the analytics views, and runs the AI jobs. Document 3 of 4; read the PRD first.

## BE-0. Scope and conventions

**Covers PRD features:** F1, F2, F3, F4 (server side), F5 (analytics views), F6, F7.

**Conventions (apply everywhere):**

| Rule | Detail |
| --- | --- |
| IDs | Every record has a UUID. Stock events use a client-generated UUID so retries never duplicate |
| Money | Integer kobo (₦1 = 100 kobo). Never floats |
| Quantities | Integers in the item's base unit (e.g. pieces, vials). No fractional stock |
| Time | Stored in UTC; API returns ISO 8601 with offset. Reporting periods use Africa/Lagos dates |
| Tenancy | Every row carries facility\_id. Every query is filtered by the caller's facility |
| API style | JSON over HTTPS, versioned under /api/v1. snake\_case field names |
| Errors | One shape for all errors: { "error": { "code": "STRING\_CODE", "message": "human text", "details": {} } } |
| Pagination | Cursor-based: ?limit=50&cursor=\<opaque>; response has next\_cursor or null |
| Immutability | Stock events are never updated or deleted. Corrections are new Reversal events |
| Deletion of catalogue rows | Soft delete only (is\_active = false) |

**Requirement IDs:** BE-DM (data model), BE-RULE (business rules), BE-AUTH, BE-API, BE-SYNC, BE-IMP (import), BE-VIEW (analytics views), BE-AI, BE-SEED, BE-AC (acceptance criteria).

## BE-DM. Data model

All tables have id (UUID), created\_at and updated\_at unless stated. Required fields are marked \*.

| ID | Entity | Fields |
| --- | --- | --- |
| BE-DM-01 | facility | name\*, state, lga, timezone\* (default Africa/Lagos), currency\* (default NGN), system\_code (optional link to an official dataset region, e.g. NGA-R01, used to join app data with the official data in the dashboard) |
| BE-DM-02 | department | facility\_id\*, name\*, is\_active\* |
| BE-DM-03 | user | facility\_id\*, full\_name\*, email\* (unique), password\_hash\*, role\* (admin, logger, viewer), is\_active\* |
| BE-DM-04 | item | facility\_id\*, name\*, category\* (drug, consumable, reagent, equipment, other), base\_unit\* (e.g. vial), pack\_size (units per pack), reorder\_level, lead\_time\_days\* (default 7), shelf\_life\_days, waste\_weight\_grams (per unit, for M6), is\_active\*, version\* (integer, for sync) |
| BE-DM-05 | supplier | facility\_id\*, name\*, phone, is\_active\* |
| BE-DM-06 | batch | facility\_id\*, item\_id\*, batch\_number\*, expiry\_date (required when item.category = drug), unit\_cost\_kobo\*, supplier\_id, received\_at\*. Unique on (facility\_id, item\_id, batch\_number) |
| BE-DM-07 | stock\_event | id\* (client UUID), facility\_id\*, type\* (STOCK\_IN, USAGE, WASTE, COUNT\_ADJUST, TRANSFER, REVERSAL), item\_id\*, batch\_id, quantity\* (positive integer; direction comes from type; 0 allowed only for a zero-difference COUNT\_ADJUST, BE-RULE-02), department\_id, to\_department\_id (TRANSFER only), waste\_reason (WASTE only: EXPIRED, DAMAGED, SPOILED, LOST, OVERSTOCK\_DISPOSAL), reverses\_event\_id (REVERSAL only), delta\_sign (COUNT\_ADJUST only: +1 or −1), group\_id (shared by events split across batches), note, occurred\_at\* (device time), recorded\_at\* (server time), user\_id\*, source\* (MANUAL, IMPORT), client\_device\_id, status\* (ACCEPTED, REJECTED), reject\_reason, warnings (list of non-blocking codes, e.g. EXPIRED\_ON\_ARRIVAL), clock\_skew (true when the server replaced a future occurred\_at, BE-SYNC-06) |
| BE-DM-08 | import\_job | facility\_id\*, created\_by\* (user), file\_name\*, file\_type\* (csv, xlsx, xls, xlsb, ods), file\_hash\* (SHA-256), file\_data (the uploaded bytes, kept in the database because the host's disk is not persistent; cleared once COMPLETED), sheet\_name, header\_row, columns (JSON), column\_mapping\* (JSON), status\* (PENDING, PREVIEWED, COMPLETED, FAILED), rows\_total, rows\_imported, rows\_rejected, rows\_duplicate, rows\_warned, errors (JSON list), warnings (JSON list), completed\_at. Each error or warning is { row, code, message, values } where row is the spreadsheet row number and values are the row's original cells |
| BE-DM-09 | forecast | facility\_id\*, item\_id\*, week\_start\*, forecast\_qty\*, method\* (MOVING\_AVG, EXP\_SMOOTHING), generated\_at\*. forecast\_qty has 2 decimals; only the latest run per item is kept (8 rows, week\_start = Monday, Lagos) |
| BE-DM-10 | recommendation | facility\_id\*, type\* (REORDER, EXPIRY\_RISK, WASTE\_ANOMALY, OVERSTOCK), item\_id, department\_id, title\*, explanation\*, evidence\* (JSON of computed numbers), estimated\_saving\_kobo, status\* (OPEN, DONE, DISMISSED), generated\_at\*, resolved\_at, resolved\_by (set by BE-API-26). At most one OPEN per (type, item\_id, department\_id), NULLs equal |
| BE-DM-11 | alert | facility\_id\*, type\* (LOW\_STOCK, NEAR\_EXPIRY, WASTE\_SPIKE, CONNECTION\_FAILING, STOCK\_CONFLICT), item\_id, connection\_id, message\*, is\_read\*, created\_at\*. Table is MVP: CONNECTION\_FAILING is raised by BE-IMP-12 and STOCK\_CONFLICT by BE-RULE-07. LOW\_STOCK, NEAR\_EXPIRY and WASTE\_SPIKE alerts and the in-app alerts screen (F8) remain Post-MVP |
| BE-DM-12 | sync\_cursor | Server-side monotonically increasing sequence number attached to every changed row (catalogue rows and events), used by pull sync |

| ID | Entity | Fields |
| --- | --- | --- |
| BE-DM-13 | db\_connection | facility\_id\*, created\_by\*, name\*, db\_type\* (POSTGRESQL, MYSQL), host\*, port\*, database\_name\*, username\*, password\_encrypted\* (encrypted at rest with CONNECTION\_ENCRYPTION\_KEY, never returned by the API), source\_table\*, column\_mapping\* (JSON, same targets as BE-IMP-02), key\_columns\* (the source row's identity: the table's primary key, detected automatically and composite keys allowed, or columns the admin picks when the table has none), cursor\_column\* (a column that only increases, e.g. updated\_at or an auto-increment id), last\_cursor (cursor value and key of the last row read), sync\_interval\_minutes\* (min 60, default 360), status\* (ACTIVE, PAUSED, FAILING), last\_sync\_at, last\_error |
| BE-DM-14 | sync\_run | connection\_id\*, trigger\* (SCHEDULED, MANUAL), started\_at\*, finished\_at, rows\_read, rows\_imported, rows\_rejected, rows\_duplicate (rows already synced, e.g. re-read or edited in the source), errors (JSON list, first 100), status\* (RUNNING, SUCCEEDED, FAILED). At most one RUNNING run per connection |

| ID | Entity | Fields |
| --- | --- | --- |
| BE-DM-15 | invitation | facility\_id\*, email\* (lower-case), role\*, full\_name, token\_hash\* (SHA-256 of the link token; the raw token is never stored here), expires\_at\* (default 7 days), invited\_by\* (user), accepted\_at, accepted\_user\_id, revoked\_at. At most one pending (not accepted, not revoked) invitation per email. The user row is created only when the invite is accepted |
| BE-DM-17 | ai\_job | facility\_id\*, trigger\* (SCHEDULED, MANUAL), status\* (RUNNING, SUCCEEDED, FAILED), started\_by, as\_of, started\_at\*, finished\_at, items\_forecast, recommendations\_created, recommendations\_updated, explained\_by\_model, error. At most one RUNNING per facility; a run RUNNING for over an hour is closed as FAILED (gap G4) |
| BE-DM-16 | email\_outbox | Removed: Vastum no longer sends email (invites are sent by the admin via mailto, BE-API-05) |

stock\_event.source also takes DB\_SYNC for rows brought in by a db\_connection.

**Not stored:** on-hand stock. It is always derived from stock\_event (BE-RULE-01).

## BE-RULE. Business rules

| ID | Rule |
| --- | --- |
| BE-RULE-01 | On-hand per batch = sum of STOCK\_IN + positive COUNT\_ADJUST − USAGE − WASTE − negative COUNT\_ADJUST, over ACCEPTED events, with REVERSALs cancelling the event they reverse. On-hand per item = sum over its batches. TRANSFER moves stock between departments and does not change facility on-hand |
| BE-RULE-02 | COUNT\_ADJUST carries the counted quantity (0 or more); the server converts it to a signed difference from current on-hand and stores the difference in quantity plus a sign field (delta\_sign: +1 or −1). With batch\_id the count is for that batch. Without batch\_id it is an item-level count against item on-hand: a shortfall is removed from batches in FEFO order (split events sharing a group\_id, as BE-RULE-03), a surplus is added to the most recently received batch, and the server writes an application log entry recording the item-level adjustment. A count equal to on-hand is stored as an ACCEPTED COUNT\_ADJUST with quantity 0 (an audit record that the count happened); this is the only event that may have quantity 0 |
| BE-RULE-03 | Batch auto-pick: if USAGE or WASTE omits batch\_id, assign the batch with the earliest expiry that has stock (First-Expired-First-Out). Items without expiry use the earliest received\_at (FIFO). If one batch is not enough, split into several events, one per batch, sharing a group\_id. USAGE auto-pick skips batches already past expiry\_date on the event's own date (expired stock must not be issued to patients); WASTE auto-pick includes them so expired stock can be written off |
| BE-RULE-04 | Cost: every outgoing event is valued at its batch's unit\_cost\_kobo. Waste value = quantity × unit\_cost\_kobo. Spend = STOCK\_IN quantity × unit\_cost\_kobo |
| BE-RULE-05 | Validation — reject (status REJECTED, keep the row, return reason) when: quantity ≤ 0; outgoing quantity > on-hand for that batch (code INSUFFICIENT\_STOCK); STOCK\_IN for a drug without expiry\_date (EXPIRY\_REQUIRED); WASTE without waste\_reason (REASON\_REQUIRED); item or department inactive or from another facility (INVALID\_REFERENCE); expiry\_date before the event's own date on STOCK\_IN (EXPIRED\_ON\_ARRIVAL, warning only, still accepted) |
| BE-RULE-06 | Idempotency: an event whose id already exists returns the stored result and creates nothing new |
| BE-RULE-07 | Ordering: events are applied in occurred\_at order and validated against stock as of their occurred\_at (batches received after that time cannot be used). A late-synced event that makes a later event invalid does not reject the later one. The late event is accepted, and if any later point in the batch's running balance goes below zero the server flags a STOCK\_CONFLICT on the item for admin review by creating an alert (BE-DM-11, type STOCK\_CONFLICT, with item\_id). At most one unread STOCK\_CONFLICT alert per item: a new conflict updates it |
| BE-RULE-08 | Reversal: only the user who logged the event or an admin can reverse it, within 30 days. A reversed event cannot be reversed again. Reversal requires a note |
| BE-RULE-09 | Expired stock: a batch past its expiry\_date with on-hand > 0 is "expired on shelf". It counts toward expiry risk until a WASTE event with reason EXPIRED is logged |
| BE-RULE-10 | Stockout event (for M4): a USAGE attempt rejected with INSUFFICIENT\_STOCK, or an item's on-hand reaching 0, counts as one stockout event per item per day |

## BE-AUTH. Authentication and permissions

| ID | Rule |
| --- | --- |
| BE-AUTH-01 | Email + password login returns a short-lived access token (15 min) and a long-lived refresh token (30 days). Passwords are hashed with a slow, salted algorithm. Password policy, applied wherever a password is set (register, accept-invite) but never on login: at least 8 characters (max 128) with at least one uppercase letter, one lowercase letter, one number and one special character (any character that is not a letter or digit, including spaces). A weak password returns VALIDATION\_ERROR on field password with a message listing what is missing |
| BE-AUTH-02 | Refresh tokens let an offline device keep its session; the client refreshes on reconnect before pushing events |
| BE-AUTH-03 | The first user to register creates the facility and becomes admin. Admins invite loggers and viewers by a single-use sign-up link that they send themselves (BE-API-05) |
| BE-AUTH-04 | Events logged offline keep the user\_id of whoever was signed in when they were logged, even if the token expired before sync. The client refreshes its token before pushing (BE-AUTH-02), keeps a separate outbox per signed-in user and blocks sign-out while events are pending (FE-AUTH-03), so events are recorded against the authenticated pushing user. A deactivated user cannot push (UNAUTHORISED) until an admin reactivates them |

**Permission matrix:**

| Action | Admin | Logger | Viewer |
| --- | --- | --- | --- |
| Manage facility, departments, users | Yes | No | No |
| Manage items and suppliers | Yes | No | No |
| Log stock events | Yes | Yes | No |
| Reverse own events | Yes | Yes | No |
| Reverse anyone's events | Yes | No | No |
| View stock, history, analytics, recommendations | Yes | Yes | Yes |
| Update recommendation status | Yes | No | No |
| Run import, manage database connections, trigger AI re-run | Yes | No | No |

## BE-API. API contract

All paths are under /api/v1. All endpoints except auth require a bearer access token. List endpoints are paginated (BE-0).

### Auth and setup

| ID | Method and path | Request | Response | Roles |
| --- | --- | --- | --- | --- |
| BE-API-01 | POST /auth/register | facility\_name, full\_name, email, password | user, facility, access\_token, refresh\_token | Public |
| BE-API-02 | POST /auth/login | email, password | user, access\_token, refresh\_token | Public |
| BE-API-03 | POST /auth/refresh | refresh\_token | access\_token | Public |
| BE-API-04 | GET /me | — | user with role and facility | All |
| BE-API-05 | POST /users/invite | email, role (logger or viewer; admins are not invited), full\_name (optional) | 201: id, email (the invitee), mailto (the recipient-only mailto: URI), role, full\_name, expires\_at and link (the single-use sign-up link). Vastum does not send email: the frontend writes the subject and body, appends them to mailto and opens the admin's own mail app to send it. The link is only shown here; re-inviting a pending email at the same facility revokes the old link and returns a new one. 409 if the email already belongs to a user or has a pending invite at another facility | Admin |
| BE-API-05a | GET /auth/invites/{token} | — | email, role, full\_name, facility\_name, expires\_at for the accept page. INVITE\_INVALID (unknown, used or revoked) or INVITE\_EXPIRED | Public |
| BE-API-05b | POST /auth/accept-invite | token, password, full\_name (required if the invite has none) | user, access\_token, refresh\_token. Creates the user with the invited role in the inviting facility; the link is single-use | Public |
| BE-API-05c | GET /users/invites/{id} | — | invitation: email, role, status (PENDING / ACCEPTED / EXPIRED / REVOKED), expires\_at. Never includes the link or token | Admin |
| BE-API-40 | GET /facility; PATCH /facility | PATCH: name, state, lga, system\_code (at least one; name cannot be cleared). Timezone and currency are fixed | facility | GET all; PATCH Admin |
| BE-API-41 | GET /users | Filters: role, is\_active. Paginated, by name | The facility's users, active and inactive (BE-DM-03, never the password hash) | Admin |
| BE-API-42 | PATCH /users/{id} | role (admin, logger, viewer) and/or is\_active | user. The only way to make someone an admin. 409 LAST\_ADMIN when the change would leave the facility without an active admin (the facility's active admins are locked while checking, so two admins cannot demote each other at once). A deactivated user's tokens stop working at once and they cannot log in | Admin |
| BE-API-43 | GET /users/invites | Filter: status (PENDING, ACCEPTED, EXPIRED, REVOKED). Paginated, newest first | invitations as BE-API-05c. Never includes the link or token | Admin |
| BE-API-06 | GET, POST /departments; PATCH /departments/{id} | name, is\_active | department | GET all; write Admin |
| BE-API-07 | GET, POST /items; PATCH /items/{id} | item fields (BE-DM-04); GET supports ?search=&category= | item | GET all; write Admin |
| BE-API-08 | GET, POST /suppliers; PATCH /suppliers/{id} | name, phone | supplier | GET all; write Admin |

### Stock and events

| ID | Method and path | Request | Response | Roles |
| --- | --- | --- | --- | --- |
| BE-API-10 | POST /events | One event (BE-DM-07 fields). STOCK\_IN also takes batch\_number, expiry\_date, unit\_cost\_kobo, supplier\_id and creates or reuses the batch | { events: [ … ] }: the stored event(s) with status, reject\_reason, waste\_value\_kobo and warnings (list of non-blocking codes, e.g. EXPIRED\_ON\_ARRIVAL). 201 for a new event (accepted or rejected); 200 with the stored result when the id already exists (BE-RULE-06) | Admin, Logger |
| BE-API-11 | POST /events/bulk | { events: [ … up to 200 ] } | { results: [ { id, status, reject\_reason } ] } in the same order. Same per-event validation as BE-SYNC-01 | Admin, Logger |
| BE-API-12 | GET /events | Filters: item\_id, department\_id, type, from, to, user\_id, status | Paginated events | All |
| BE-API-13 | POST /events/{id}/reverse | note | The REVERSAL event | Per BE-RULE-08 |
| BE-API-14 | GET /stock | Filters: item\_id, category, department\_id, below\_reorder (bool) | Per item: on\_hand, reorder\_level, earliest\_expiry, value\_kobo | All |
| BE-API-15 | GET /stock/{item\_id}/batches | — | Per batch: batch\_number, expiry\_date, on\_hand, unit\_cost\_kobo | All |

### Analytics, AI and import

| ID | Method and path | Request | Response | Roles |
| --- | --- | --- | --- | --- |
| BE-API-20 | GET /analytics/summary | from, to (inclusive Africa/Lagos dates, both required; from after to is VALIDATION\_ERROR) | from, to, M1 waste\_value\_kobo, M2 waste\_rate (a fraction 0–1: waste ÷ (usage + waste) value; 0 when nothing was consumed), usage\_value\_kobo, M3 expiry\_loss\_kobo, M4 stockout\_events, total\_spend\_kobo, items\_near\_expiry, items\_below\_reorder. The last two are current figures, not for the period. An empty period returns zeros. Change vs the previous period is computed by the client from two calls | All |
| BE-API-21 | GET /analytics/waste | from, to, group\_by (item, category, department, reason, month) | group\_by, from, to and rows of { key, label, quantity, value\_kobo }: largest value first (month: chronological, key YYYY-MM, label e.g. "Mar 2024"). Waste with no department has key null and label "No department" | All |
| BE-API-22 | GET /analytics/trend | from, to, interval (week, month) | interval, from, to and one row per period (zeros included) of { period (first day: Monday for weeks), spend\_kobo, waste\_value\_kobo }. Only events within from–to count, so the first and last periods may be partial. At most 1,000 periods (VALIDATION\_ERROR otherwise) | All |
| BE-API-23 | GET /analytics/expiry-risk | days (30, 60 or 90; default 30) | days, total\_at\_risk\_value\_kobo and, per batch from vw\_expiry\_risk with days\_to\_expiry ≤ days (expired-on-shelf included), earliest expiry first: item, expiry\_date, days\_to\_expiry, is\_expired, on\_hand, unit\_cost\_kobo, projected\_use\_before\_expiry, at\_risk\_qty, at\_risk\_value\_kobo | All |
| BE-API-24 | GET /forecasts | item\_id (required) | { item\_id, item\_name, method, generated\_at, forecast: 8 × {week\_start, forecast\_qty}, actual: last 12 complete weeks × {week\_start, usage\_qty} (zeros included) }. forecast is \[\] and method null before the first run | All |
| BE-API-25 | GET /recommendations | status, type. Paginated, biggest estimated\_saving first (none last) | Recommendation list (BE-DM-10) with item\_name and department\_name | All |
| BE-API-26 | PATCH /recommendations/{id} | status (DONE, DISMISSED) | recommendation (sets resolved\_at, resolved\_by) | Admin |
| BE-API-27 | POST /ai/run | — | { job\_id, status } (starts the BE-AI job for the facility in the background; if one is already running, that job is returned) | Admin |
| BE-API-39 | GET /ai/jobs/{id} | — | ai\_job (BE-DM-17), for the "Re-analyse" progress display | All |
| BE-API-28 | POST /imports | multipart file (CSV or spreadsheet) | 201: import\_job with detected columns, first 20 rows (sample\_rows), rows\_total and suggested\_mapping | Admin |
| BE-API-29 | POST /imports/{id}/preview | column\_mapping | Exact dry run of every row, rolled back: totals (valid, invalid, duplicate, warned), the first 50 row results, and the items, departments and suppliers that would be created. Saves the mapping and sets status PREVIEWED. Nothing is written | Admin |
| BE-API-30 | POST /imports/{id}/commit | — | import\_job with rows\_imported, rows\_rejected, rows\_duplicate, rows\_warned, errors, warnings. Requires a preview first (409 otherwise). Committing a COMPLETED job returns its report unchanged; a FAILED job can be committed again | Admin |
| BE-API-30a | GET /imports/{id} | — | import\_job (the report, without the file) | Admin |
| BE-API-31 | GET /config/dashboard | — | { embed\_url } for the analyst dashboard (from DASHBOARD\_EMBED\_URL; null when unset) | All |
| BE-API-37 | GET /alerts | Filters: is\_read (bool), type. Paginated, newest first | Alert list (BE-DM-11) | Admin |
| BE-API-38 | PATCH /alerts/{id} | is\_read | alert | Admin |

### Database connections

| ID | Method and path | Request | Response | Roles |
| --- | --- | --- | --- | --- |
| BE-API-32 | POST /connections/test | db\_type, host, port, database\_name, username, password | { ok, read\_only, tables: \[ … \] } or CONNECTION\_FAILED / NOT\_READ\_ONLY | Admin |
| BE-API-33 | POST /connections/preview | connection fields + source\_table | columns and first 20 rows | Admin |
| BE-API-34 | POST /connections; GET /connections; PATCH /connections/{id} | BE-DM-13 fields (password write-only); PATCH can change name, mapping, key columns, cursor column, interval, status (ACTIVE, PAUSED) and credentials (host, port, database, username, password: re-tested before saving) | connection without password | Admin |
| BE-API-35 | POST /connections/{id}/sync | — | sync\_run (RUNNING; starts now and runs BE-IMP-09 to 12 in the background). 409 if a sync is already running for the connection | Admin |
| BE-API-36 | GET /connections/{id}/runs | paginated | sync\_run list, newest first | Admin |

**Error codes:** VALIDATION\_ERROR, UNAUTHORISED, FORBIDDEN, NOT\_FOUND, INSUFFICIENT\_STOCK, EXPIRY\_REQUIRED, REASON\_REQUIRED, INVALID\_REFERENCE, ALREADY\_REVERSED, REVERSAL\_WINDOW\_CLOSED, IMPORT\_MAPPING\_INVALID, CONNECTION\_FAILED, NOT\_READ\_ONLY, INVITE\_INVALID, INVITE\_EXPIRED, LAST\_ADMIN.

## BE-MAIL. Outgoing email

Removed. Vastum does not send email: invite links are returned to the admin, who sends them from their own mail app (BE-API-05). Invite tokens are still never logged (the /auth/invites/{token} path is redacted in access logs). Password reset is planned separately.

## BE-SYNC. Sync protocol

Clients push events they logged offline, then pull everything that changed since their last cursor. Events are append-only, so merging never overwrites anything.

| ID | Endpoint or rule | Detail |
| --- | --- | --- |
| BE-SYNC-01 | POST /sync/push | Body: { device\_id, events: [ … up to 200 ] }. Each event is validated on its own: a malformed event comes back REJECTED with VALIDATION\_ERROR (not stored; its id is echoed when readable) and never blocks the rest. Valid events go through BE-RULE-05/06/07 in occurred\_at order. Events without a client\_device\_id are stamped with device\_id, and are recorded against the authenticated user who pushes them (BE-AUTH-04). Returns { results: [ { id, status, reject\_reason } ] } in input order. Admin, Logger |
| BE-SYNC-02 | GET /sync/pull?since=\<cursor> | Returns everything changed after the cursor: items, departments, suppliers, batches and stock\_events (accepted and rejected; last 90 days only on the first pull, i.e. without since). Max 1,000 rows per page; while next\_cursor is set the client keeps pulling with since=next\_cursor, then stores cursor. The last page also carries stock\_snapshot (per item: on\_hand, value\_kobo, earliest\_expiry), batch\_snapshot (on\_hand for every batch with non-zero stock) and recommendations (every OPEN one, as BE-API-25). The cursor is opaque. It records the database snapshot of the previous pull, so rows written by transactions still in flight at that moment are delivered on the next pull and never skipped |
| BE-SYNC-03 | Order of operations | Client always pushes before it pulls, so its own events come back with server status |
| BE-SYNC-04 | Catalogue conflicts | Items, departments and suppliers carry version. A write with an older version is rejected with STALE\_VERSION and the current record; the client keeps the server copy (last write wins on the server) |
| BE-SYNC-05 | Event conflicts | Never merged or overwritten. Rejected events come back with status REJECTED and a reason for the client to show |
| BE-SYNC-06 | Clock skew | If occurred\_at is more than 5 minutes in the future of server time, the server replaces it with recorded\_at and sets clock\_skew = true on the stored event. Applies to every path that logs events |
| BE-SYNC-07 | Batch size | Each event in a push is committed on its own; one failed event never blocks the rest |

## BE-IMP. Import pipeline (MVP: file upload and direct database link)

| ID | Step | Detail |
| --- | --- | --- |
| BE-IMP-01 | Upload | Accept CSV (UTF-8 with or without BOM, or Latin-1; comma, semicolon or tab separated) or a spreadsheet (.xlsx, .xls, .xlsb, .ods; the first sheet with data) up to 5 MB and 10,000 data rows. Detect the header row within the first 10 rows (title rows above it are skipped) and the columns; return the first 20 rows and a suggested mapping from the column names |
| BE-IMP-02 | Mapping | { columns: { target: column }, fixed: { target: value } }. Target fields: item\_name\*, category, base\_unit, event\_type\* (a column, or a fixed type for the whole file), quantity\*, batch\_number, expiry\_date, unit\_cost (NGN, converted to kobo), department\_name, to\_department\_name (TRANSFER destination), supplier\_name, waste\_reason, occurred\_at\*. Fields marked \* must be mapped. Fixed values are allowed for event\_type, category, base\_unit, department\_name, to\_department\_name, supplier\_name and waste\_reason. Event types and waste reasons accept common wording, case-insensitive (e.g. Received / Issued / Expired / Transferred). REVERSAL rows cannot be imported (no reference to the original event). A bad mapping returns IMPORT\_MAPPING\_INVALID listing each problem |
| BE-IMP-03 | Matching | Items are matched by case-insensitive name within the facility; unknown items are created with the row's category (else other) and base unit (else unit). Departments (source and destination) and suppliers are matched the same way and created if missing. Nothing is created during preview |
| BE-IMP-04 | Validation | Each row goes through BE-RULE-05. Quantities must be whole numbers. Dates accept YYYY-MM-DD, DD/MM/YYYY (day first), ISO date-times and spreadsheet date cells; a date without a time is 00:00 Africa/Lagos. Unit cost accepts ₦, NGN and thousands separators. A STOCK\_IN without a batch number gets a generated one, IMPORT-\<expiry or NOEXP>-\<unit cost in kobo>, so rows of the same lot share a batch. A batch number stored as a number in a spreadsheet is imported as given with a BATCH\_NUMBER\_NUMERIC warning (leading zeros may be lost). Invalid rows are collected with row number, code, message and original values |
| BE-IMP-05 | Commit | Valid rows become stock events with source = IMPORT, recorded against the committing admin with the note "Imported from \<file>, row \<n>". Rows are applied in occurred\_at order; rows with the same timestamp go STOCK\_IN first, then USAGE, WASTE and TRANSFER, then COUNT\_ADJUST, then file order. Work is committed in chunks of 500 rows. The job records totals, errors and warnings; an unexpected failure marks it FAILED and it can be committed again |
| BE-IMP-06 | Safety | Re-uploading the same file must not double-import: each row gets a deterministic UUID from (facility, import file hash, row number). Rows that were already imported are counted as rows\_duplicate |

**Direct database link (MVP).** For hospitals whose existing inventory, pharmacy or hospital management system runs on PostgreSQL or MySQL. Other database types and API ingest are Post-MVP.

| ID | Step | Detail |
| --- | --- | --- |
| BE-IMP-07 | Test | Check the address (BE-IMP-13), connect with the given credentials (10-second timeout, CONNECTION\_FAILED), list tables, and confirm the account is read-only, rejecting with NOT\_READ\_ONLY if it can write. PostgreSQL: not a superuser, cannot create roles or databases, and no INSERT, UPDATE, DELETE or TRUNCATE on any table. MySQL: no write privilege in SHOW GRANTS. Every query also runs in a read-only transaction with a statement timeout |
| BE-IMP-08 | Preview | For the chosen source\_table, return its columns, the first 20 rows, its primary key and a suggested mapping; mapping uses the same targets and rules as BE-IMP-02 to 04 |
| BE-IMP-09 | Incremental pull | Each sync selects rows after the stored (cursor value, key) in (cursor\_column, key\_columns) order, at most 5,000 rows per run, then stores the (cursor value, key) of the last row read, so rows sharing a cursor value are never skipped. For timestamp cursors each sync also re-reads the last 10 minutes before the stored cursor, to catch rows the source committed late. Only rows from the 12 months before the link was created onwards are ever imported (by the mapped occurred\_at column), on every sync, so older history touched later in the source never leaks in. A source row edited after it was synced keeps its id and is counted as a duplicate: edits are not copied, because ledger events are never changed |
| BE-IMP-10 | Schedule | A background job runs every connection whose last\_sync\_at + sync\_interval\_minutes has passed. Syncs never overlap for one connection |
| BE-IMP-11 | No duplicates | Each source row gets a deterministic UUID from (connection\_id, the row's key\_columns values), so re-reading a row never creates a second event (BE-RULE-06) |
| BE-IMP-12 | Failure | A failed run records the error, keeps the stored cursor, and retries next interval. After 3 failed runs in a row the status becomes FAILING and an alert is raised (BE-DM-11, type CONNECTION\_FAILING, with connection\_id; at most one unread per connection). FAILING connections keep retrying; the next successful run sets the status back to ACTIVE and marks the alert read |
| BE-IMP-13 | Security | Credentials are encrypted with a server-held key, never logged and never returned. Queries are read-only, parameterised, and limited to the mapped table and columns (names taken from the table's own column list and quoted). Only Admins can create, view or change connections. Deferred (open risk): an address guard against server-side request forgery, refusing internal addresses and Vastum's own database; until it exists any host can be linked |

## BE-VIEW. Analytics views (shared with the data analyst)

Read-only database views that both the API (BE-API-20–23) and the analyst's dashboard read, so numbers always match: the API queries the views only. Formulas must follow the Data Analysis spec (DA-MET). Every view uses ACCEPTED events with reversals netted out (a reversed event and its REVERSAL both drop out), carries facility\_id, and reports Africa/Lagos dates. The analyst gets a read-only database user, analyst\_ro, that can see these views only: it is created when ANALYST\_DB\_PASSWORD is set (LOGIN, read-only by default, SELECT on every vw\_\* view, no grant on any table). If the app's database user cannot create roles (e.g. managed Postgres), the migration logs a warning and carries on; the role is then created by hand and the grants re-run.

| ID | View | One row per | Columns |
| --- | --- | --- | --- |
| BE-VIEW-01 | vw\_event\_valued | accepted stock event | event fields + item name, category, department name, batch expiry, unit\_cost\_kobo, value\_kobo, signed\_qty, lagos\_date. Events without a batch (TRANSFER, zero-difference counts) have value\_kobo null |
| BE-VIEW-02 | vw\_stock\_on\_hand | batch | item, batch, expiry\_date, on\_hand, value\_kobo, days\_to\_expiry |
| BE-VIEW-03 | vw\_spend\_monthly | item × department × month | spend\_kobo, usage\_qty, usage\_value\_kobo, waste\_qty, waste\_value\_kobo |
| BE-VIEW-04 | vw\_waste\_detail | WASTE event | item, category, department, reason, quantity, value\_kobo, weight\_grams, lagos\_date |
| BE-VIEW-05 | vw\_usage\_weekly | item × week | usage\_qty (input to forecasting). Weeks start on Monday; the series is dense (zero weeks included) from the week of the item's first event to the current week |
| BE-VIEW-06 | vw\_expiry\_risk | batch with on\_hand > 0 and an expiry date | projected\_use\_before\_expiry, at\_risk\_qty, at\_risk\_value\_kobo, days\_to\_expiry, is\_expired, weekly\_use. Projected demand up to a batch's expiry is floor(weekly use × max(days\_to\_expiry, 0) ÷ 7), consumed by the item's batches in FEFO order; expired-on-shelf stock is fully at risk (BE-RULE-09). Weekly use comes from vw\_weekly\_use\_projection |
| BE-VIEW-07 | vw\_stockouts | item × day with a stockout | rejected\_usage, reached\_zero (per BE-RULE-10: an outflow leaving the item's running on-hand, in occurred\_at order, at or below 0), and the department of the day's first triggering event |
| BE-VIEW-08 | vw\_recommendations | recommendation | all fields + item name, department name (built with the recommendation table, BE-AI) |
| BE-VIEW-10 | vw\_weekly\_use\_projection | item | weekly\_use and method. The mean of the item's stored forecast weeks, rounded to 2 decimals (method MOVING\_AVG or EXP\_SMOOTHING); for items without a forecast, USAGE in the last 8 complete weeks ÷ 8 (method AVG\_LAST\_8\_WEEKS) |
| BE-VIEW-11 | vw\_item\_stock | item | on\_hand, value\_kobo, earliest\_expiry, reorder\_level, is\_active, below\_reorder (active items with on\_hand ≤ reorder\_level; DA-MET-07) |

| ID | View | One row per | Columns |
| --- | --- | --- | --- |
| BE-VIEW-09 | vw\_facility\_quarterly | item category × department × calendar quarter | system\_code, year\_quarter (format "2020 Q2", matching the official date table), quarter\_start, usage\_qty, waste\_qty, waste\_value\_kobo, spend\_kobo, stockout\_days (item-days from vw\_stockouts, counted in the department of the triggering event). Lets the dashboard join app data to the official health\_performance rows on system\_code + year\_quarter |

The official dataset itself is loaded by the analyst straight into the dashboard tool; the backend does not store it in MVP.

## BE-AI. AI jobs

One job runs nightly at 02:00 Africa/Lagos and on demand (BE-API-27). Steps run in this order and write to forecast and recommendation. All numbers are computed here; the language model only writes title and explanation from the evidence JSON.

| ID | Step | Logic |
| --- | --- | --- |
| BE-AI-01 | Forecast | Per active item, from vw\_usage\_weekly, using complete Monday-start Lagos weeks before the week of the run (from the week of the item's first event). Fewer than 8 weeks of history: mean of the last 4 (or fewer) weeks, method MOVING\_AVG. 8 weeks or more: exponential smoothing, method EXP\_SMOOTHING; until DA-MOD arrives, simple exponential smoothing (AI\_FORECAST\_METHOD=ses, default) or Holt's linear trend (holt), smoothing constants fitted per item by grid search on one-step-ahead squared error over the last 156 weeks. Forecast the 8 weeks starting with the current week; never negative; 2 decimals. Items without a complete week get no forecast. The rules below use f = mean of the 8 weeks, rounded to 2 decimals |
| BE-AI-02 | Reorder | Skipped for items with fewer than 4 weeks of history. sd = sample std dev of the last 26 complete weeks. safety\_stock = ⌈1.65 × sd × √(lead\_time\_days / 7)⌉. reorder\_point = ⌈f × lead\_time\_days / 7 + safety\_stock⌉. on\_hand counts in-date stock only. If on\_hand ≤ reorder\_point, recommend order qty = ⌈f × (lead\_time\_days / 7 + 4) + safety\_stock − on\_hand⌉, rounded up to pack\_size; nothing when that is 0. Type REORDER, item-level (no department), no estimated\_saving |
| BE-AI-03 | Expiry risk | Same arithmetic as vw\_expiry\_risk: for batches with stock and an expiry date in FEFO order, demand up to a batch's expiry D = ⌊f × max(days to expiry, 0) ÷ 7⌋ is used batch by batch; what is left is at risk, and already-expired stock is fully at risk (BE-RULE-09). One recommendation per item when the item's total at\_risk\_value\_kobo ≥ ₦10,000; evidence lists the at-risk batches. Type EXPIRY\_RISK; estimated\_saving = at\_risk\_value\_kobo |
| BE-AI-04 | Overstock | Skipped for items with fewer than 4 weeks of history. If in-date on\_hand > 12 × f, recommend pausing orders. keep = ⌈8 × f⌉; excess = on\_hand − keep, valued from the batches that would be used last (latest expiry). Type OVERSTOCK; estimated\_saving = value of the excess |
| BE-AI-05 | Waste anomaly | Per item × department, weekly waste value (vw\_waste\_detail). The last complete week against the 8 before it (missing weeks = 0): z = (this week − mean) / sample std dev. If this week ≥ ₦5,000 and z ≥ 2, recommend investigation; when the std dev is 0, any week ≥ ₦5,000 above the mean counts (z null). Type WASTE\_ANOMALY; estimated\_saving = this week − mean |
| BE-AI-06 | Explanation | New recommendations, and open ones whose evidence changed, get template text first; then the language model (GEMINI\_MODEL) is asked for a JSON title (≤ 80 characters) and explanation (≤ 300) from the evidence and pre-formatted naira amounts, with a fixed prompt: use only the numbers given, no percentages, no medical advice. Biggest saving first, at most GEMINI\_MAX\_CALLS\_PER\_RUN calls (default 20) spaced GEMINI\_MIN\_INTERVAL\_SECONDS apart (default 4), 10-second timeout each. A reply is discarded, keeping the template, when it is not valid JSON, too long, or contains a number or percentage not found in the evidence, item or department name. Without GEMINI\_API\_KEY, templates only. The job never fails because of the model |
| BE-AI-07 | De-duplication | Do not create a new OPEN recommendation if an OPEN one of the same type exists for the same item and department; update its evidence instead (re-worded only if the evidence changed). After a recommendation is marked DONE or DISMISSED, the same (type, item, department) is not recommended again for 7 days. An OPEN recommendation whose condition has cleared stays OPEN until someone marks it |
| BE-AI-08 | Runs and as-of date | Nightly at 02:00 Africa/Lagos for every facility, on demand (BE-API-27), and from the command line (`python -m app.jobs ai-run [--as-of YYYY-MM-DD]`). Each run is an ai\_job (BE-DM-17). The run is as of AI\_AS\_OF\_DATE when set, else today in Lagos (the demo ledger is seeded up to yesterday, so today is the normal case): stock is taken as of the end of that day and "this week" is that day's week |

## BE-SEED. Seed data

| ID | Requirement |
| --- | --- |
| BE-SEED-01 | A command creates one demo facility ("Demo General Hospital, Lagos", system\_code NGA-R01 unless the analyst picks another Nigerian region), 5 departments (Emergency, Pharmacy, Theatre, Maternity, Male Ward), 3 users (one per role) and 40–60 items across all categories. Command: `python -m app.seed.cli --seed 42 [--reset] [--from --to] [--items N]`. It refuses to run when the demo facility exists unless `--reset` is given. `--reset` deletes only the demo facility's rows, in one transaction that disables and then re-enables the stock\_event immutability trigger |
| BE-SEED-02 | It generates stock events from 2018-01-01 up to yesterday (Lagos; `--to` cannot be later, since events are stamped during the day). Quarters after the drivers file's last one (the official dataset ends 2024 Q4) reuse that quarter's drivers and phase. It uses the Data Analysis spec parameters (DA-SYN): prices, base volumes, the quarterly demand drivers from the official regional data, pandemic-phase lead times and ordering behaviour, and waste patterns. Generation must run in minutes; if it does not, reduce the catalogue before the timespan |
| BE-SEED-03 | Events go through the same validation as real events (BE-RULE-05), so seeded data is internally consistent. Seeded events are stored with source IMPORT and client\_device\_id `seed-<seed>`. The only REJECTED rows are the planted USAGE attempts refused with INSUFFICIENT\_STOCK (the stockouts, BE-RULE-10) |
| BE-SEED-04 | The generator is deterministic from a seed value, so every teammate gets identical data: event, facility, department, user and item ids are uuid5 values derived from the seed. Batch ids are assigned by the ledger; batch numbers are deterministic |
| BE-SEED-05 | It plants the three DA-SYN-10 stories for the demo: Acute Pandemic stockouts of respiratory items, a Recovery-phase expiry pile-up from panic-buying, and a theatre surge as the elective backlog clears |

## BE-AC. Acceptance criteria

| ID | Criterion |
| --- | --- |
| BE-AC-01 | Posting the same event twice creates exactly one event |
| BE-AC-02 | USAGE above on-hand returns INSUFFICIENT\_STOCK and is stored as REJECTED |
| BE-AC-03 | Waste value equals quantity × the batch's unit cost for every waste event in vw\_waste\_detail |
| BE-AC-04 | A push of 200 offline events with 3 invalid ones accepts 197 and returns 3 reasons |
| BE-AC-05 | /analytics/summary totals equal the same totals computed directly from the views |
| BE-AC-06 | After seeding and one AI run, at least 5 OPEN recommendations exist, including one of each of EXPIRY\_RISK, REORDER and WASTE\_ANOMALY |
| BE-AC-07 | A Viewer calling any write endpoint receives FORBIDDEN |
| BE-AC-08 | Importing the same file twice imports its rows once |

| ID | Criterion |
| --- | --- |
| BE-AC-09 | A test connection with a read-write account is refused with NOT\_READ\_ONLY |
| BE-AC-10 | Two syncs of an unchanged source table import its rows once; a row added to the source appears after the next sync |
| BE-AC-11 | No API response or log line contains a connection password |
