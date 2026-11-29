# PRD — Waste Analysis & Forecasting Platform

Nov 29, 2026 · @Kamadeen Baiyewu Olumuyiwa

A hospital inventory app where staff log stock manually (online or offline), and analytics plus AI show where waste happens and how to cut it. Built for the 10Alytics Global Hackathon 2026, Health track.

## 0. Agent guide

This is document 1 of 4. Read it first; the three functional specs build on it.

| Doc | Purpose | ID prefix |
| --- | --- | --- |
| PRD (this doc) | What the product does and why; MVP boundary | F (features), M (metrics) |
| Functional Spec — Frontend | Screens, client behaviour, offline storage, sync client | FE |
| Functional Spec — Backend | Data model, business rules, API, sync server, jobs, AI logic | BE |
| Functional Spec — Data Analysis | Datasets, metric definitions, notebook, model evaluation, dashboard, impact | DA |

Links: [Functional Spec — Frontend](https://claude.ai/artifact/9DfSUc8yse9dqJpd5pgUYc) · [Functional Spec — Backend](https://claude.ai/artifact/7WzQrBb4FoQ5F8Qs81YLPu) · [Functional Spec — Data Analysis](https://claude.ai/artifact/4FsEYqAptJo7CpWRvPrfjz)

**Rules for agents and team members:**

1. Every requirement has a stable ID (e.g. FE-LOG-03). Reference IDs in commits, PRs and tickets.
2. If two docs conflict, the order of authority is: Backend API contract (BE-API) > Data metric definitions (DA-MET) > Frontend spec > PRD.
3. Anything marked **MVP** must work in the demo. Anything marked **Post-MVP** is not built unless all MVP items pass.
4. Never invent new endpoints, fields or metrics. Propose them as a change to the owning spec first.
5. Money is in Nigerian naira (NGN), stored as integer kobo. Dates and times are stored in UTC and shown in Africa/Lagos time.

**Glossary:**

| Term | Meaning |
| --- | --- |
| Facility | One hospital or clinic |
| Department | A ward or unit inside a facility (e.g. Emergency, Pharmacy) |
| Item | A catalogue entry (e.g. "Syringe 5 ml") |
| Batch | One received lot of an item, with its own expiry date and unit cost |
| Stock event | One logged movement: Stock In, Usage, Waste, Count Adjustment, Transfer, Reversal |
| On-hand stock | Quantity currently held; always derived from stock events, never typed in directly |
| Waste | Stock removed without patient use: expired, damaged, spoiled, lost, overstock disposal |
| Waste value | Wasted quantity × the unit cost of the batch it came from |
| Outbox | The client-side queue of events logged offline, waiting to sync |
| Recommendation | An AI-generated action with an estimated saving |

## 1. Problem and solution

**Problem.** Hospitals over-order some supplies and run out of others. Stock expires on shelves, waste goes unrecorded, and nobody can see which items, wards or habits cause the most loss. Many Nigerian facilities track stock on paper or spreadsheets, often with unreliable internet.

**Solution.** A web app that works offline. Staff log stock in, usage and waste in a few taps. The system records what everything costs, shows where waste is concentrated, forecasts demand, and recommends specific actions with a naira saving attached. Hospitals that already run an inventory, pharmacy or hospital management system bring their existing records in, so they start with their history instead of a blank slate.

**SDG 12 alignment:**

| Target | How the product contributes |
| --- | --- |
| 12.5 Reduce waste through prevention and reuse | Expiry warnings and redistribution prevent stock becoming waste |
| 12.2 Efficient use of natural resources | Demand forecasting matches orders to real usage |
| 12.7 Sustainable public procurement | Reorder recommendations stop unnecessary purchases in public hospitals |

## 1b. Official challenge brief and dataset

The organisers' [Health Track folder](https://drive.google.com/drive/folders/1yzjchjj5GMOLUcM-bXeISxjlqzgCXSly) sets the scenario: we are healthcare operations analysts advising a regional health authority board on serving more patients, keeping supplies available and cutting avoidable waste.

| Topic | What the organisers give | What it means for us |
| --- | --- | --- |
| Data | A synthetic dataset: 32 countries, 212 fictional regions, 2018–2024 by quarter. Covers beds, ICU occupancy, emergency waits, elective waits, mortality, readmissions, length of stay, disease prevalence, health spend per person, and an annual workforce survey (staff, vacancies, burnout) | It has **no supply, stock, waste or procurement data**. Our app supplies that missing layer; its demo ledger is simulated and driven by one Nigerian region's figures, so both stories share one timeline |
| Required analysis | Five areas: pandemic shock in acute care, elective backlog, health spending, workforce strain, disease trends | The data analyst delivers these in a report and dashboard (DA-BRF) |
| Required report | Executive summary (3–5 findings with numbers + one recommendation), detailed analysis with visuals on capacity, supply availability, wastage and procurement, and environmental impact, method notes, actionable insights | Capacity visuals come from the official data; supply, waste, procurement and environmental visuals come from our app and impact model |
| Rules | Every visual carries a synthetic-data footer; no figure is cited as real-world evidence; "no pattern found" is a valid finding | Applies to the app's demo screens too (FE-0-10) |

**Our pitch in one line:** the official data shows where the system came under strain; our app measures and cuts the supply waste that strain causes inside each facility.

## 2. Users, roles and success metrics

| Role | Who | Can do |
| --- | --- | --- |
| Admin | Facility manager or head pharmacist | Everything: set up facility, departments, items, users; view all data |
| Logger | Storekeeper, pharmacist, ward nurse in charge | Log stock events; view stock and history |
| Viewer | Management, auditors | View dashboard, reports and recommendations only |

**Success metrics.** These are the numbers the product reports and the demo proves. Exact formulas live in the Data Analysis spec (DA-MET).

| ID | Metric | What it shows |
| --- | --- | --- |
| M1 | Waste value (NGN) per period | How much money is lost to waste |
| M2 | Waste rate (%) | Share of consumed stock value that was wasted rather than used |
| M3 | Expiry loss (NGN) | Waste caused by expiry specifically |
| M4 | Stockout events per period | Whether stock was available when needed |
| M5 | Projected saving from recommendations (NGN) | Impact the AI claims, before and after |
| M6 | Waste avoided (kg) and CO₂e avoided | Environmental impact for the impact assessment |
| M7 | Time to log one event (seconds) | Whether manual logging is fast enough to be used |

**Demo targets (MVP):** M7 under 15 seconds for a repeat item; dashboard shows M1–M4 across all four pandemic phases; at least 5 recommendations with M5 values.

## 3. Core features

| ID | Feature | What it does | MVP? | Owner specs |
| --- | --- | --- | --- | --- |
| F1 | Setup and access | Accounts with roles; facility, departments, item catalogue and suppliers | MVP | FE, BE |
| F2 | Manual logging | Log Stock In, Usage, Waste (with reason), Count Adjustment and Transfer; corrections by reversal; full history | MVP | FE, BE |
| F3 | Spend records | Unit cost captured per batch; spend and waste value by item, category, department and month | MVP | FE, BE, DA |
| F4 | Offline mode | App opens and logging works with no internet; events sync automatically when back online | MVP | FE, BE |
| F5 | Analysis dashboard | KPI cards in the app plus a full interactive dashboard built by the data analyst and embedded in the app | MVP | FE, BE, DA |
| F6 | AI forecasting and recommendations | Demand forecast, reorder suggestions, expiry risk, waste anomaly alerts, and plain-language recommendations with NGN savings | MVP | BE, DA |
| F7 | Import from existing systems | Hospitals with an existing inventory, pharmacy or hospital management system bring their data in. MVP: export from that system to CSV or spreadsheet and upload with column mapping. Or link their database directly (read-only) for scheduled automatic sync | MVP (file import, plus direct read-only link to PostgreSQL or MySQL) | FE, BE |
| F8 | Alerts and reports | In-app alerts (low stock, near expiry, waste spike); export monthly report | Post-MVP | FE, BE |

API ingest and database connectors beyond PostgreSQL and MySQL (the rest of F7) are **Post-MVP** and appear in the pitch as roadmap.

## 4. MVP scope

The MVP is one facility, logged by hand, demoed on a simulated 2018–2024 ledger tied to an official Nigerian region, with forecasts and recommendations visible end to end.

**In the MVP:**

- One facility per account; multiple departments
- All five event types plus reversal
- Batch-level expiry and unit cost
- Offline logging with automatic sync
- App KPI cards and recommendations panel
- Embedded analyst dashboard (needs internet)
- Nightly AI run plus a manual "Re-analyse" button
- Import from existing systems: CSV/spreadsheet export uploaded with column mapping, or a direct read-only link to the hospital's PostgreSQL or MySQL database with scheduled sync
- Simulated demo ledger driven by the official dataset (one Nigerian region), with item prices from real public data

**Out of the MVP:**

- Multiple facilities per organisation and cross-facility transfers
- API ingest, and database connectors beyond PostgreSQL and MySQL
- Email alerts and PDF reports
- Barcode scanning, RFID or sensors
- Budgets
- Patient-level usage attribution

**Key user flows:**

1. **Log usage.** Logger opens the app → picks Usage → searches item → enters quantity and department → saves. The event is stored locally at once and syncs when online.
2. **Log waste.** Logger picks Waste → item → batch (defaults to the earliest expiry) → quantity → reason → saves. Waste value is calculated by the backend.
3. **Receive stock.** Logger picks Stock In → item → batch number, expiry, quantity, unit cost, supplier → saves. A new batch is created.
4. **Work offline.** Connection drops → a badge shows "Offline · 3 pending" → logging continues → connection returns → events sync → badge shows "Synced". Any rejected event is listed with a reason.
5. **Act on a recommendation.** Admin opens Dashboard → sees "₦85,000 of Ceftriaxone will expire unused" → opens it to see the evidence → marks it Done or Dismissed.
6. **Import existing records.** Admin exports stock records from the hospital's existing system as a spreadsheet, uploads it → maps its columns to fields → previews → confirms → sees an import report (rows imported, rows rejected and why).
7. **Link an existing database.** Admin opens Import → Link database → enters the database type, address and read-only credentials → tests the connection → picks the stock table → maps its columns → sets a sync interval. New rows then arrive automatically, and each sync shows rows imported and rejected.

## 5. Constraints, assumptions and deliverables

**Constraints:**

- Logging must work with no internet. The embedded dashboard may need internet.
- Logging must not slow clinical work: no required field beyond item, quantity and event-specific essentials.
- The demo uses a simulated ledger driven by the official (synthetic) dataset, with every source documented. Every chart carries the synthetic-data footer. No real patient data is stored anywhere.
- The demo video is capped at 10 MB.

**Assumptions:**

- Staff have a smartphone, tablet or shared PC with a modern browser.
- Each facility enters its own unit costs; the app does not fetch market prices.
- AI never invents numbers. Every figure in a recommendation is computed by the backend; the language model only writes the explanation.

**Hackathon deliverables and owners:**

| Deliverable | Owner |
| --- | --- |
| Analytical report for the board (challenge brief) | Data analyst, reviewed by everyone |
| Project proposal | Everyone |
| Dataset (official + processed) with sources | Data analyst |
| Notebooks: data checks, brief analysis, simulation, model, impact | Data analyst |
| Trained forecasting model | Data analyst → Backend |
| Interactive dashboard | Data analyst |
| Working prototype | Frontend + Backend |
| Code repository with README and docs | Everyone |
| Impact assessment | Data analyst |
| Final slides | Everyone |
| Demo video (≤ 10 MB) | Everyone |
