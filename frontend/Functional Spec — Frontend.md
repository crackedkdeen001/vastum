# Functional Spec — Frontend

Nov 29, 2026 · @Kamadeen Baiyewu Olumuyiwa

The frontend is an installable web app that works offline. It lets staff log stock in seconds, shows stock and history, and presents KPIs, recommendations and the analyst's embedded dashboard. Document 2 of 4; read the PRD first. All data comes from the Backend spec API (BE-API, BE-SYNC).

## FE-0. Scope and global rules

**Covers PRD features:** F1, F2, F3 (display), F4 (client side), F5 (KPI cards + embed), F6 (display), F7 (upload UI).

**Requirement IDs:** FE-NAV, FE-AUTH, FE-SET (setup), FE-LOG, FE-STK (stock), FE-HIS (history), FE-DSH (dashboard), FE-ANA (embedded analytics), FE-REC, FE-FC (forecast), FE-IMP, FE-OFF (offline), FE-AC.

| ID | Global rule |
| --- | --- |
| FE-0-01 | Mobile first: every screen works at 360 px wide; logging is fully usable one-handed |
| FE-0-02 | Installable: the app has a manifest and icon so it can be added to a phone home screen |
| FE-0-03 | Every data screen has four states: loading, empty (with a hint), error (with retry), and offline (shows cached data with a "last synced" time) |
| FE-0-04 | Money is received in kobo and shown as ₦ with thousands separators, no decimals (e.g. ₦85,000) |
| FE-0-05 | Dates are shown in Africa/Lagos time as DD MMM YYYY (e.g. 29 Nov 2026) |
| FE-0-06 | The sync badge (FE-OFF-05) is visible on every screen |
| FE-0-07 | Buttons and controls are at least 44 px tall; text contrast meets WCAG AA |
| FE-0-08 | The UI hides actions the user's role cannot perform (BE-AUTH permission matrix); the backend still enforces them |
| FE-0-09 | Never compute business numbers (stock, waste value, forecasts) on the client except the optimistic stock estimate in FE-OFF-07; always display server values |
| FE-0-10 | Demo builds show a persistent footer on dashboard, recommendation and analytics screens and under every chart: "Synthetic data — simulated for the 10Alytics Hackathon; not real-world evidence" (required by the challenge brief, DA-SRC-10). A build flag turns it off for real deployments |

## FE-NAV. Screen map

Bottom tab bar on mobile, side bar on desktop. Logger lands on Log; Admin and Viewer land on Dashboard.

| ID | Route | Screen | Roles | API used |
| --- | --- | --- | --- | --- |
| FE-NAV-01 | /login, /register | Sign in, create facility | Public | BE-API-01, 02 |
| FE-NAV-02 | /log | Quick log (tabs per event type) | Admin, Logger | BE-API-10, BE-SYNC-01 |
| FE-NAV-03 | /stock | Stock list | All | BE-API-14 |
| FE-NAV-04 | /stock/:itemId | Item detail: batches, forecast, recent events | All | BE-API-15, 24, 12 |
| FE-NAV-05 | /history | Event history | All | BE-API-12, 13 |
| FE-NAV-06 | /dashboard | KPI cards, waste charts, recommendations | All | BE-API-20–23, 25 |
| FE-NAV-07 | /recommendations | Full recommendation list | All | BE-API-25, 26, 27 |
| FE-NAV-08 | /analytics | Embedded analyst dashboard | All | BE-API-31 |
| FE-NAV-09 | /import | Import wizard | Admin | BE-API-28–30 |
| FE-NAV-10 | /settings | Facility, departments, items, suppliers, users | Admin (others see profile only) | BE-API-04–08 |
| FE-NAV-11 | /sync | Sync status and rejected events | All | Local outbox |

## FE-AUTH and FE-SET. Sign-in and setup

| ID | Requirement |
| --- | --- |
| FE-AUTH-01 | Register form: facility name, full name, email, password (min 8 chars). On success store tokens and go to the setup wizard |
| FE-AUTH-02 | Tokens are kept in persistent client storage so the app opens signed in when offline. Refresh the access token silently on 401 or on reconnect |
| FE-AUTH-03 | Sign-out clears tokens but warns first if the outbox has unsynced events, and blocks sign-out until they sync or the user confirms discarding them |
| FE-SET-01 | Setup wizard (first admin login): 1) add departments, 2) add items or jump to Import, 3) invite users. Each step skippable |
| FE-SET-02 | Settings lists departments, items, suppliers and users with add, edit and deactivate (no hard delete) |
| FE-SET-03 | Item form fields follow BE-DM-04; category is a fixed select; lead time defaults to 7 days |

## FE-LOG. Quick log screen

| ID | Requirement |
| --- | --- |
| FE-LOG-01 | Tabs: Usage (default), Waste, Stock In, Count, Transfer. The last used tab is remembered |
| FE-LOG-02 | Item picker: type-ahead search over the cached catalogue (works offline); shows the 8 most recently used items as one-tap chips above the search |
| FE-LOG-03 | Usage fields: item\*, quantity\* (numeric keypad, +/− steppers), department\* (defaults to the user's last department), note |
| FE-LOG-04 | Waste fields: item\*, batch (defaults to earliest expiry; shows expiry and on-hand per batch), quantity\*, reason\* (Expired, Damaged, Spoiled, Lost, Overstock disposal as large buttons), department, note |
| FE-LOG-05 | Stock In fields: item\*, batch number\*, expiry date\* (required for drugs), quantity\*, unit cost in ₦\*, supplier; client converts ₦ to kobo |
| FE-LOG-06 | Count fields: item\*, batch\*, counted quantity\*. Shows the current expected on-hand next to the input |
| FE-LOG-07 | Transfer fields: item\*, batch, quantity\*, from department\*, to department\* (must differ) |
| FE-LOG-08 | Save writes the event to the outbox with a new UUID and occurred\_at = device time, clears quantity and note, keeps item and department, and shows a toast "Saved · will sync" or "Saved · synced" |
| FE-LOG-09 | Inline validation before save: quantity > 0; quantity ≤ cached on-hand for Usage, Waste and Transfer (warning only when offline, because the cache may be stale) |
| FE-LOG-10 | Repeat logging of a recent item must take ≤ 3 taps after opening the screen (PRD M7) |

## FE-STK. Stock

| ID | Requirement |
| --- | --- |
| FE-STK-01 | List of items with on-hand, unit, earliest expiry and a status pill: OK, Low (≤ reorder level), Out, Expiring (≤ 30 days) |
| FE-STK-02 | Search, filter by category and status, sort by name, on-hand or expiry |
| FE-STK-03 | Item detail: batches table (batch, expiry, on-hand, unit cost), a forecast chart (12 weeks actual + 8 weeks forecast from BE-API-24), open recommendations for the item, and the last 20 events |

## FE-HIS. History

| ID | Requirement |
| --- | --- |
| FE-HIS-01 | Reverse-chronological event list with filters: type, item, department, user, date range, status |
| FE-HIS-02 | Each row shows type icon, item, quantity, department, user, time, and a sync status icon (pending, synced, rejected) |
| FE-HIS-03 | Unsynced local events appear at the top marked pending, merged with server events |
| FE-HIS-04 | Reverse action (per BE-RULE-08) opens a dialog requiring a note; works offline by queueing a REVERSAL event |

## FE-DSH. Dashboard (native, works offline from cache)

| ID | Requirement |
| --- | --- |
| FE-DSH-01 | Period selector: This month (default), Last month, Last 3 months, Last 12 months, and a pandemic phase selector (Pre-Pandemic, Acute Pandemic, Recovery, Post-Pandemic, using the official phase dates) so the demo can show how waste and stockouts moved with the shock |
| FE-DSH-02 | KPI cards from BE-API-20: Total spend, Waste value (M1), Waste rate (M2), Expiry loss (M3), Stockout events (M4), Items near expiry, Items below reorder. Each card shows change vs the previous period |
| FE-DSH-03 | Waste breakdown chart from BE-API-21 with a toggle: by reason, category, department; bars sorted largest first |
| FE-DSH-04 | Spend vs waste trend line from BE-API-22 |
| FE-DSH-05 | Top 5 open recommendations (FE-REC-01 cards) with "See all" |
| FE-DSH-06 | Last successful responses are cached; offline shows them with "As of \<time>" |
| FE-DSH-07 | Link to the full analytics page (FE-ANA) |

## FE-ANA. Embedded analyst dashboard

| ID | Requirement |
| --- | --- |
| FE-ANA-01 | Fetch embed\_url from BE-API-31 and render it full-width in an embedded frame |
| FE-ANA-02 | When offline, show "Full analytics needs a connection" with a link back to the native dashboard instead of a broken frame |
| FE-ANA-03 | If the embed fails to load within 15 seconds, show the same fallback with a retry |

## FE-REC. Recommendations

| ID | Requirement |
| --- | --- |
| FE-REC-01 | Card: type icon, title, estimated saving in ₦ (largest first), item and department, generated date |
| FE-REC-02 | Expanding a card shows the explanation and the evidence numbers as a small table (from the evidence JSON) |
| FE-REC-03 | Admin sees Done and Dismiss buttons (BE-API-26); others see status only |
| FE-REC-04 | Filter by status and type; Admin sees a "Re-analyse now" button (BE-API-27) that shows progress, then refreshes the list |

## FE-FC. Forecast chart

| ID | Requirement |
| --- | --- |
| FE-FC-01 | On item detail: actual weekly usage as a solid line, forecast as a dashed line, reorder point as a horizontal reference line, and a label stating the method used |

## FE-IMP. Import wizard (Admin)

| ID | Requirement |
| --- | --- |
| FE-IMP-01 | Step 1: upload CSV or spreadsheet (≤ 5 MB); show detected columns and the first 20 rows (BE-API-28) |
| FE-IMP-02 | Step 2: map each target field (BE-IMP-02) to a source column via selects; auto-suggest by matching names; required fields flagged until mapped |
| FE-IMP-03 | Step 3: preview validation (BE-API-29): counts of valid and invalid rows, first 50 errors with row number and reason |
| FE-IMP-04 | Step 4: commit (BE-API-30) and show the import report; offer a download of rejected rows as CSV |
| FE-IMP-05 | Import requires a connection; when offline the wizard is disabled with an explanation |

## FE-OFF. Offline storage and sync client

**Local stores** (persistent browser database, per signed-in user):

| Store | Contents | Filled by |
| --- | --- | --- |
| catalogue | items, departments, suppliers (with version) | Pull sync |
| batches | batches with on\_hand | Pull sync |
| stock\_snapshot | per-item on\_hand and status at last sync | Pull sync |
| events | server events from the last 90 days | Pull sync |
| outbox | events logged locally: id, payload, created\_at, attempts, state (PENDING, SENDING, ACCEPTED, REJECTED), reject\_reason | Logging screens |
| cache | last responses of dashboard and recommendation endpoints with fetched\_at | Online screens |
| meta | sync\_cursor, last\_sync\_at, device\_id (UUID created once per install) | Sync client |

**Requirements:**

| ID | Requirement |
| --- | --- |
| FE-OFF-01 | App shell (pages, styles, scripts, icons) is cached by a service worker so the app opens with no network after the first visit |
| FE-OFF-02 | Every log action writes to outbox first, then attempts to send; the UI never waits on the network to confirm a save |
| FE-OFF-03 | Sync runs: on app start, when the browser reports back online, every 60 seconds while online and the outbox is not empty, and on the "Sync now" button |
| FE-OFF-04 | Sync order (BE-SYNC-03): refresh token if needed → push PENDING outbox events in batches of 200 (BE-SYNC-01) → update each to ACCEPTED or REJECTED → pull since cursor (BE-SYNC-02) → save cursor and last\_sync\_at |
| FE-OFF-05 | Sync badge states: Synced (green), Syncing (spinner), "Offline · N pending" (amber), "N rejected" (red, tappable to /sync) |
| FE-OFF-06 | Network failure during push leaves events PENDING with attempts + 1; retry uses backoff (5 s, 30 s, 2 min, then every 5 min). Events are never dropped automatically |
| FE-OFF-07 | Optimistic stock: displayed on-hand = stock\_snapshot on\_hand adjusted by PENDING outbox events, labelled "estimated" until synced |
| FE-OFF-08 | /sync screen lists rejected events with the server reason and lets the user edit and resubmit (as a new event with a new UUID) or discard |
| FE-OFF-09 | Catalogue edits made offline by an Admin are queued; a STALE\_VERSION response replaces the local copy with the server copy and notifies the user |
| FE-OFF-10 | Local data is cleared on sign-out (after the FE-AUTH-03 check) |

## FE-AC. Acceptance criteria

| ID | Criterion |
| --- | --- |
| FE-AC-01 | With the network disabled after one online visit, the app opens, the item search works, and 10 Usage events can be logged |
| FE-AC-02 | Re-enabling the network syncs those 10 events within 60 seconds with no user action, and the badge returns to Synced |
| FE-AC-03 | Logging a repeat Usage of a recent item takes ≤ 3 taps and ≤ 15 seconds on a mid-range phone |
| FE-AC-04 | An event rejected by the server appears on /sync with its reason, and can be fixed and resubmitted |
| FE-AC-05 | Dashboard KPI values match BE-API-20 exactly (no client recomputation) |
| FE-AC-06 | A Viewer sees no log, reverse, import, settings-edit or recommendation-action controls |
| FE-AC-07 | Offline, the analytics page shows the fallback message, not a broken frame |
| FE-AC-08 | Import of a 500-row sample file completes through all four wizard steps and shows a correct report |
