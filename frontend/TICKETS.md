# Frontend Implementation Plan

All tickets reference spec IDs from `Functional Spec — Frontend.md` and the PRD.
Ticket IDs: `T-[AREA]-[NN]`. Reference these in commits and PRs alongside spec IDs.

**Dependency legend:** A ticket listed under "Requires" must be merged before this one starts.

---

## Epic 1 — Project Setup & Infrastructure

### T-SETUP-01 · Vite + TypeScript + React scaffold
Init Vite project with the `react-ts` template. Install all core dependencies (React Router v7, TanStack Query, Zustand, Dexie.js, React Hook Form, Zod, Recharts, Lucide React, date-fns, date-fns-tz). Configure `@/` path alias. Add `.env.example` with `VITE_API_URL` and `VITE_DEMO_MODE`.

**Requires:** —
**Spec refs:** FE-0-01, FE-0-02
**AC:**
- `npm run dev` starts without errors
- TypeScript compiles with strict mode, zero errors
- `@/` alias resolves from `src/`
- `.env.example` documents all required env vars

---

### T-SETUP-02 · Tailwind CSS + design tokens
Install Tailwind CSS. Extend `tailwind.config.ts` with every token from `AGENTS.md`: full color palette (bg, surface, border, ink, accent, monitor-\*, status, heatmap), custom radii (22px cards, 12px heatmap cells, 999px buttons/chips), spacing scale, and shadow/ring utilities for the status dot and monitor glow.

**Requires:** T-SETUP-01
**Spec refs:** AGENTS.md (Design direction, Colors, Shape)
**AC:**
- All custom color tokens available as Tailwind utilities (e.g. `bg-monitor-bg`, `text-accent`, `border-border`)
- Custom radii available (e.g. `rounded-card`, `rounded-chip`)
- Monitor glow utility produces `box-shadow: 0 0 12px #2DD4BF`
- Status dot ring utility produces `box-shadow: 0 0 0 4px <color>22`

---

### T-SETUP-03 · Google Fonts
Add `<link>` preconnect and stylesheet tags to `index.html` loading Space Grotesk (300/400/500), Plus Jakarta Sans (400/500/600), and JetBrains Mono (400/500). Set CSS variables and apply via Tailwind `fontFamily` config.

**Requires:** T-SETUP-01
**Spec refs:** AGENTS.md (Typography)
**AC:**
- All three fonts load from Google Fonts
- `font-display` (body) uses Plus Jakarta Sans
- `font-grotesk` utility applies Space Grotesk with `font-variant-numeric: tabular-nums`
- `font-mono-label` utility applies JetBrains Mono at 11px, uppercase, `letter-spacing: 0.06em`

---

### T-SETUP-04 · PWA manifest + service worker
Configure `vite-plugin-pwa`. Write `manifest.json` (app name "Vastum", teal theme colour `#0F766E`, icons at 192px and 512px). Configure Workbox to cache the app shell (pages, styles, scripts, icons).

**Requires:** T-SETUP-01
**Spec refs:** FE-0-02, FE-OFF-01
**AC:**
- App can be installed from the browser ("Add to home screen" prompt appears)
- After one online visit, disabling the network and reloading still opens the app (FE-AC-01)

---

### T-SETUP-05 · Dexie.js database schema
Define the Dexie database class with all 7 stores and their TypeScript interfaces. Apply indexes needed for query patterns (item lookup in catalogue, cursor-based pull in events, state filter in outbox).

**Requires:** T-SETUP-01
**Spec refs:** FE-OFF (local stores table)

| Store | Key fields |
|---|---|
| `catalogue` | `id`, `version` (items, departments, suppliers) |
| `batches` | `id`, `itemId`, `on_hand` |
| `stock_snapshot` | `itemId`, `on_hand`, `status` |
| `events` | `id`, `occurred_at`, `type`, `itemId` |
| `outbox` | `id`, `state` (PENDING/SENDING/ACCEPTED/REJECTED), `attempts`, `created_at`, `reject_reason` |
| `cache` | `key`, `data`, `fetched_at` |
| `meta` | `sync_cursor`, `last_sync_at`, `device_id` |

**AC:**
- DB opens on first visit; all 7 stores accessible
- TypeScript types exported for every store record
- `device_id` UUID created once and persists across sessions

---

### T-SETUP-06 · HTTP client
Wrap `fetch` (or Axios) with: base URL from `VITE_API_URL`, automatic `Authorization: Bearer <token>` injection from authStore, 401 → silent refresh → retry interceptor, and an offline guard that rejects immediately with a typed `OfflineError` when `navigator.onLine` is false.

**Requires:** T-SETUP-01, T-SETUP-07
**Spec refs:** FE-AUTH-02
**AC:**
- Every request includes the auth header
- A 401 triggers one token refresh attempt, then retries the original request transparently
- When offline, requests fail fast with `OfflineError` (not a timeout)
- Base URL is read from env, never hard-coded

---

### T-SETUP-07 · Zustand stores
Two stores:

`authStore` — `{ user, role, accessToken, refreshToken, isAuthenticated }`. Persists to `localStorage`. Hydrates on app load.

`syncStore` — `{ status: 'synced' | 'syncing' | 'offline' | 'rejected', pendingCount, rejectedCount, lastSyncAt }`. Derived from Dexie outbox live query + network state.

**Requires:** T-SETUP-01, T-SETUP-05
**Spec refs:** FE-OFF-05
**AC:**
- `authStore` survives page reload (tokens re-read from `localStorage`)
- `syncStore.status` and `pendingCount` update in real time as outbox changes

---

## Epic 2 — Design System

### T-DS-01 · Button + Input primitives
`Button` with variants: `primary`, `secondary`, `ghost`, `destructive`; sizes: `sm` (h-9), `md` (h-11), `lg` (h-12). Fully rounded (999px). `Input` and `Textarea` with consistent border and focus ring using `border-border` / `ring-accent-tint`.

**Requires:** T-SETUP-02
**Spec refs:** AGENTS.md (Shape), FE-0-07
**AC:**
- All button variants render with correct colours from design tokens
- Minimum height 44px on `md` and `lg` (FE-0-07)
- Text contrast ≥ 4.5:1 on all variants

---

### T-DS-02 · Badge / StatusPill
Single `Badge` component with variants: `ok` (teal), `low` (amber), `out` (red), `expiring` (amber), `pending` (neutral), `synced` (teal), `rejected` (red). Fully rounded, 12–13px text, 24px+ height.

**Requires:** T-SETUP-02
**Spec refs:** FE-STK-01, FE-HIS-02, AGENTS.md (Status colors)
**AC:**
- Each variant uses only the designated status colour
- Never uses a status colour for decoration

---

### T-DS-03 · Card component
`bg-surface`, `border border-border`, `rounded-card` (22px), `p-6`, no shadow.

**Requires:** T-SETUP-02
**Spec refs:** AGENTS.md (Shape, spacing)
**AC:**
- Card renders with the exact spec values
- No box-shadow applied

---

### T-DS-04 · Monitor panel component
Dark surface (`bg-monitor-bg`, `border-monitor-border`, `rounded-card`). Accepts children. Exports `MonitorMetric` (36px Space Grotesk, `-0.03em` tracking, `text-monitor-text`) and `MonitorLiveDot` (teal glow `box-shadow: 0 0 12px #2DD4BF`).

**Requires:** T-SETUP-02, T-SETUP-03
**Spec refs:** AGENTS.md (Monitor panel); used only on the dashboard vitals strip
**AC:**
- Monitor panel is visually distinct from all light-surface cards
- Teal glow only appears on the LIVE dot, nowhere else
- Component is not used outside of the dashboard KPI strip

---

### T-DS-05 · Typography components
- `MetricValue` — Space Grotesk, `tabular-nums`, accepts size prop for hero (76px), monitor (36px), and default (24px)
- `SectionTitle` — Plus Jakarta Sans 600, 17–18px
- `MicroLabel` — JetBrains Mono, 11px, uppercase, `letter-spacing: 0.06em`

**Requires:** T-SETUP-03
**Spec refs:** AGENTS.md (Typography, Scale)
**AC:**
- Metric figures never use Plus Jakarta Sans
- Body copy never uses Space Grotesk
- `MicroLabel` is uppercase regardless of input casing

---

### T-DS-06 · Screen state components
Four reusable states: `LoadingSkeleton` (pulsing placeholder matching the target layout), `EmptyState` (icon + message + hint slot), `ErrorState` (message + retry button), `OfflineState` (message + "Last synced: DD MMM YYYY HH:mm" from syncStore).

**Requires:** T-SETUP-02, T-DS-03
**Spec refs:** FE-0-03
**AC:**
- Every data-fetching page uses all four states
- `OfflineState` reads `lastSyncAt` from syncStore and formats in Africa/Lagos time (FE-0-05)

---

### T-DS-07 · Layout shell + navigation
`AppShell` with:
- Bottom tab bar on `< md`: Log, Stock, History, Dashboard + overflow for Recommendations / Analytics / Import / Settings / Sync
- Left sidebar on `≥ md`: same items expanded with labels
- `SyncBadge` pinned top-right on mobile, inline in sidebar on desktop
- Role-aware: Logger tab bar hides Dashboard shortcut to recommendations action buttons

**Requires:** T-DS-01, T-DS-02, T-SETUP-07
**Spec refs:** FE-NAV, FE-0-06, FE-0-08
**AC:**
- Shell renders at 360px without horizontal scroll
- `SyncBadge` visible on every screen (FE-0-06)
- Logger sees Log, Stock, History, Dashboard; no Import or Settings edit controls
- Admin and Viewer land on `/dashboard`; Logger lands on `/log`

---

### T-DS-08 · Money + date formatters
`lib/money.ts` — `formatKobo(kobo: number): string` → `₦85,000` (kobo ÷ 100, thousands separator, no decimals). `lib/date.ts` — `formatDate(utc: string): string` → `29 Nov 2026` in Africa/Lagos time using `date-fns-tz`.

**Requires:** T-SETUP-01
**Spec refs:** FE-0-04, FE-0-05
**AC:**
- `formatKobo(8500000)` returns `"₦85,000"`
- `formatDate` correctly adjusts UTC → Africa/Lagos (UTC+1)
- Both throw on invalid input rather than silently returning wrong values

---

### T-DS-09 · Synthetic data footer
`DemoFooter` component: persistent banner reading "Synthetic data — simulated for the 10Alytics Hackathon; not real-world evidence." Rendered by a `useDemoMode()` hook that reads `import.meta.env.VITE_DEMO_MODE`.

**Requires:** T-SETUP-02
**Spec refs:** FE-0-10
**AC:**
- Footer appears on dashboard, recommendations, analytics screens, and under every chart when `VITE_DEMO_MODE=true`
- Footer is completely absent when `VITE_DEMO_MODE` is not set or `false`

---

## Epic 3 — Auth

### T-AUTH-01 · Register page (`/register`)
Form: facility name, full name, email, password. RHF + Zod. On success: store tokens in authStore + `localStorage`, redirect to setup wizard.

**Password requirements** (live checklist — updates on every keystroke, all 5 must be green before submit enables):
- Minimum 8 characters
- At least one uppercase letter
- At least one lowercase letter
- At least one number
- At least one special character

**Requires:** T-DS-01, T-SETUP-06, T-SETUP-07
**Spec refs:** FE-AUTH-01, FE-NAV-01
**AC:**
- Password checklist renders below the password field and updates on every keystroke
- Submit button disabled until all 5 rules pass
- Zod schema enforces the same 5 rules (catches paste-and-submit without typing)
- Password field has show/hide toggle
- On success, tokens are stored and user is redirected to setup wizard
- BE-API-02 is called

---

### T-AUTH-02 · Login page (`/login`)
Form: email, password. On success: store tokens, redirect to `/dashboard` (Admin/Viewer) or `/log` (Logger).

**Requires:** T-DS-01, T-SETUP-06, T-SETUP-07
**Spec refs:** FE-AUTH-01, FE-NAV-01
**AC:**
- Role-based redirect works correctly for all three roles
- Error message shown on wrong credentials
- BE-API-01 is called

---

### T-AUTH-03 · Route guards
`RequireAuth` — redirects to `/login` if `!isAuthenticated`. `RequireRole` — accepts an array of allowed roles, redirects to `/dashboard` if the user's role is not in it. Applied to the router.

**Requires:** T-SETUP-07
**Spec refs:** FE-0-08, FE-AUTH-02
**AC:**
- Navigating to any protected route while unauthenticated redirects to `/login`
- Logger navigating to `/import` or `/settings` (edit controls) is redirected
- Viewer navigating to `/log` is redirected

---

### T-AUTH-04 · Token persistence + silent refresh
authStore persists to `localStorage`. HTTP client interceptor: on 401, call refresh endpoint, update `accessToken` in store + `localStorage`, retry original request once. On browser `online` event, trigger a refresh if the token is within 5 minutes of expiry.

**Requires:** T-SETUP-06, T-SETUP-07
**Spec refs:** FE-AUTH-02
**AC:**
- App opens authenticated after a page reload (tokens read from `localStorage`)
- A 401 mid-session triggers one silent refresh and the original request succeeds
- After coming back online, stale token is refreshed before the next sync run

---

### T-AUTH-05 · Sign-out with outbox check
Sign-out button in sidebar/settings. Before clearing: query Dexie outbox for PENDING/SENDING events. If any exist, show a dialog: "N unsynced events — wait for sync or discard?" Two actions: cancel (dismisses), or "Discard and sign out" (clears all). On sign-out: clear authStore, `localStorage`, and all 7 Dexie stores.

**Requires:** T-SETUP-05, T-SETUP-07
**Spec refs:** FE-AUTH-03, FE-OFF-10
**AC:**
- With a pending outbox, sign-out button shows the warning dialog
- With an empty outbox, sign-out proceeds immediately
- After sign-out, navigating back to any route redirects to `/login`
- Dexie stores are empty after sign-out

---

### T-AUTH-06 · Setup wizard
Three-step wizard shown only on first Admin login (gated by a `setup_complete` flag in `meta` store). Steps: 1) Add departments, 2) Add items or jump to Import, 3) Invite users. Each step has a "Skip" button. On finish or all skipped: set `setup_complete = true`, redirect to `/dashboard`.

**Requires:** T-AUTH-01, T-SETUP-05
**Spec refs:** FE-SET-01
**AC:**
- Wizard only appears on first login; subsequent logins skip it
- Each step is individually skippable
- Completing or skipping all steps redirects to `/dashboard`

---

### T-AUTH-07 · Invite acceptance page (`/invite/accept`)
Logger or Viewer receives an email from the Admin containing a one-time invite link. Clicking it lands on `/invite/accept?token=xxx`.

**Flow:**
1. Page mounts → call backend to validate the token (BE-API-INV-01). If invalid or expired → show "This invite link has expired. Ask your admin to resend." with no form.
2. Valid token → show the user's pre-filled email (read-only) and two fields: full name\* and password\* (same 5-rule checklist as T-AUTH-01).
3. On submit → call BE-API-INV-02 (activate account with name + password + token) → backend returns auth tokens → store in authStore + `localStorage` → redirect to `/log` (Logger) or `/dashboard` (Viewer), based on role returned by the backend.

**Password requirements** (same as T-AUTH-01, shown as a live checklist):
- Minimum 8 characters
- At least one uppercase letter
- At least one lowercase letter
- At least one number
- At least one special character

**Requires:** T-DS-01, T-SETUP-06, T-SETUP-07
**Spec refs:** FE-AUTH-01, FE-NAV-01
**AC:**
- An expired or invalid token shows the error state, no form rendered
- Email field is read-only (pre-filled from token validation response)
- Password checklist updates on every keystroke; all 5 rules must be green before submit is enabled
- On success, tokens are stored and user is redirected to `/log` (Logger) or `/dashboard` (Viewer)
- Visiting `/invite/accept` while already authenticated redirects to the user's home route

---

## Epic 4 — Offline & Sync Engine

### T-OFF-01 · Sync engine core
`sync/engine.ts` — orchestrates: (1) silent token refresh if needed, (2) push PENDING outbox events in batches of 200 to BE-SYNC-01, (3) mark each event ACCEPTED or REJECTED with server reason, (4) pull events since `sync_cursor` from BE-SYNC-02, (5) save new events to Dexie `events`, (6) update `sync_cursor` and `last_sync_at` in `meta`. Update `syncStore` throughout.

Triggers: app start, `window` `online` event, every 60 s while online and outbox is non-empty, manual "Sync now" button.

**Requires:** T-SETUP-05, T-SETUP-06, T-SETUP-07
**Spec refs:** FE-OFF-03, FE-OFF-04
**AC:**
- After logging 10 events offline and re-enabling the network, all 10 sync within 60 s with no user action (FE-AC-02)
- `syncStore.status` transitions correctly: Offline → Syncing → Synced
- Push and pull run in the correct order every time

---

### T-OFF-02 · Retry backoff
On push failure (network error or 5xx): increment `attempts`, set state back to PENDING, schedule next retry. Backoff: 5 s, 30 s, 2 min, then every 5 min indefinitely. Never auto-drop events.

**Requires:** T-OFF-01
**Spec refs:** FE-OFF-06
**AC:**
- Retry timing matches spec exactly
- After 4+ failures, retries continue every 5 min
- Event is never removed from outbox unless ACCEPTED or manually discarded by user

---

### T-OFF-03 · Optimistic stock display
`sync/optimistic.ts` — `getOptimisticOnHand(itemId)`: take `stock_snapshot.on_hand`, subtract PENDING Usage/Waste/Transfer-out events and add PENDING Stock In events from outbox. Return `{ value, isEstimated }`. Used by the item picker, stock list, and stock detail.

**Requires:** T-SETUP-05
**Spec refs:** FE-OFF-07
**AC:**
- Displayed on-hand reflects pending outbox events immediately after logging
- "estimated" label appears whenever `isEstimated === true`
- Label disappears once events are ACCEPTED and a pull sync has updated `stock_snapshot`

---

### T-OFF-04 · Catalogue pull sync
On every successful pull sync: refresh `catalogue`, `batches`, and `stock_snapshot` stores from their respective BE endpoints. If the server returns `STALE_VERSION` for a catalogue edit queued in the outbox: replace the local copy with the server version and show an in-app notification.

**Requires:** T-OFF-01
**Spec refs:** FE-OFF-04, FE-OFF-09
**AC:**
- Item type-ahead search works with no network after one successful sync (FE-AC-01)
- `STALE_VERSION` response triggers a visible notification and local catalogue is replaced

---

### T-OFF-05 · Sync screen (`/sync`)
List all REJECTED outbox events with their `reject_reason`. Each row: event summary + reason + two actions: "Edit and resubmit" (opens the original log form pre-filled; saving creates a new event with a new UUID) and "Discard" (removes from outbox). `syncStore.rejectedCount` badge on the nav tab is tappable and links here.

**Requires:** T-OFF-01, T-DS-06
**Spec refs:** FE-OFF-08, FE-OFF-05
**AC:**
- Every REJECTED event appears with its server reason (FE-AC-04)
- Resubmit creates a new UUID event in the outbox, not an edit of the rejected one
- Discarding removes the event from outbox permanently
- Empty state shown when no rejected events

---

## Epic 5 — Quick Log (`/log`)

### T-LOG-01 · Log screen shell + tab persistence
Tabs: Usage (default), Waste, Stock In, Count, Transfer. Last-used tab stored in `localStorage`. Each tab renders its own form component.

**Requires:** T-DS-07, T-AUTH-03
**Spec refs:** FE-LOG-01
**AC:**
- Tab selection persists across navigation away and back
- Logger and Admin can access; Viewer cannot

---

### T-LOG-02 · Item picker
Type-ahead search filtering the cached `catalogue` store (Dexie live query — works offline). Displays 8 most-recently-used items as chip buttons above the search input, ordered by recency. Tapping a chip selects the item immediately.

**Requires:** T-OFF-04, T-DS-01
**Spec refs:** FE-LOG-02, FE-LOG-10
**AC:**
- Search returns results with no network (FE-AC-01)
- Recent items chips are correct and update after each save
- Selecting a recent item + entering quantity + saving = ≤ 3 taps (FE-AC-03, PRD M7)

---

### T-LOG-03 · Usage form
Fields: item\* (item picker), quantity\* (numeric input with +/− steppers and numeric keyboard on mobile), department\* (select, defaults to last-used), note (optional). Save writes to outbox; clears quantity + note; keeps item + department. Toast: "Saved · will sync" / "Saved · synced".

**Requires:** T-LOG-02, T-OFF-01
**Spec refs:** FE-LOG-03, FE-LOG-08, FE-LOG-09
**AC:**
- Save is instant (no network wait)
- Validation: qty > 0; qty > cached on-hand shows a warning (not a block) when offline
- Toast appears within 200 ms of tap

---

### T-LOG-04 · Waste form
Fields: item\* (picker), batch select (defaults to earliest expiry; shows expiry date and on-hand per batch), quantity\*, reason\* (Expired / Damaged / Spoiled / Lost / Overstock disposal as full-width buttons), department (optional), note (optional).

**Requires:** T-LOG-02, T-OFF-01
**Spec refs:** FE-LOG-04
**AC:**
- Batch list shows expiry and on-hand for each batch
- Default batch is the earliest-expiry batch with stock > 0
- Reason buttons are large enough to tap one-handed (≥ 44px)

---

### T-LOG-05 · Stock In form
Fields: item\* (picker), batch number\* (text), expiry date\* (date picker, required for drugs — `category === 'drug'`), quantity\*, unit cost\* (₦ input — client converts ₦ → kobo before writing to outbox), supplier (optional select).

**Requires:** T-LOG-02, T-DS-08
**Spec refs:** FE-LOG-05
**AC:**
- Kobo stored in outbox = entered ₦ value × 100
- Expiry required when item category is `drug`; optional otherwise
- Supplier select populated from cached `catalogue.suppliers`

---

### T-LOG-06 · Count form
Fields: item\* (picker), batch\* (select), counted quantity\* (numeric). Shows "Expected: N `unit`" (from optimistic on-hand) next to the quantity input.

**Requires:** T-LOG-02, T-OFF-03
**Spec refs:** FE-LOG-06
**AC:**
- Expected on-hand shown and labelled "estimated" if outbox is non-empty
- Saving logs a Count Adjustment event to outbox

---

### T-LOG-07 · Transfer form
Fields: item\* (picker), batch (optional select), quantity\* (numeric), from department\*, to department\*. Inline error if from = to.

**Requires:** T-LOG-02, T-OFF-01
**Spec refs:** FE-LOG-07
**AC:**
- Selecting the same department in both fields shows an inline error and blocks save
- Departments populated from cached `catalogue`

---

## Epic 6 — Stock (`/stock`, `/stock/:itemId`)

### T-STK-01 · Stock list
List all items with on-hand quantity, unit, earliest expiry date, and a `StatusPill`. Search by name, filter by category and status, sort by name / on-hand / expiry. Paginated or virtual-scrolled for large catalogues. All four screen states applied.

**Requires:** T-DS-02, T-DS-06, T-OFF-04, T-DS-08
**Spec refs:** FE-STK-01, FE-STK-02
**AC:**
- Status pills are correct: OK / Low (≤ reorder level) / Out / Expiring (≤ 30 days)
- Offline shows cached data with OfflineState header
- Search and filters work while offline (against Dexie)

---

### T-STK-02 · Item detail (`/stock/:itemId`)
Four sections: (1) batches table (batch ID, expiry, on-hand, unit cost formatted with `formatKobo`), (2) forecast chart (T-FC-01), (3) open recommendations for this item, (4) last 20 events.

**Requires:** T-STK-01, T-DS-08
**Spec refs:** FE-STK-03
**AC:**
- Batches table shows correct on-hand (optimistic if outbox non-empty)
- Navigating to this page from the item picker in `/log` works
- All four screen states applied

---

### T-FC-01 · Forecast chart
Recharts `ComposedChart`: solid line for 12 weeks of actual weekly usage, dashed line for 8-week forecast from BE-API-24, horizontal `ReferenceLine` for the reorder point, text label stating the forecast method (from API response).

**Requires:** T-STK-02, T-DS-09
**Spec refs:** FE-FC-01
**AC:**
- Solid vs dashed lines visually distinct
- Reorder point line labelled
- Method label rendered below or on the chart
- Chart is responsive (fills container width)

---

## Epic 7 — History (`/history`)

### T-HIS-01 · Event history list
Reverse-chronological list of events. Filters: event type, item, department, user, date range, sync status. Each row: type icon (Lucide), item name, quantity + unit, department, user display name, time (formatted with `formatDate`), sync status icon (pending / synced / rejected).

Merge local PENDING outbox events at the top of the list, clearly marked.

**Requires:** T-DS-02, T-DS-06, T-DS-08, T-OFF-01
**Spec refs:** FE-HIS-01, FE-HIS-02, FE-HIS-03
**AC:**
- Unsynced events appear at the top with a pending indicator
- Filters are combinable
- Offline shows cached server events + local outbox events together

---

### T-HIS-02 · Reverse action
On any ACCEPTED event row, a "Reverse" action (Admin and Logger only). Opens a dialog: "Reason for reversal" (required text). On confirm: writes a REVERSAL event to the outbox (references the original event ID). Works offline.

**Requires:** T-HIS-01, T-OFF-01
**Spec refs:** FE-HIS-04
**AC:**
- Reason field is required; save is blocked if empty
- Reversal event appears immediately in the history list as pending
- Viewer does not see the Reverse action (FE-AC-06)

---

## Epic 8 — Dashboard (`/dashboard`)

### T-DSH-01 · Period selector
Segmented control: This month / Last month / Last 3 months / Last 12 months. Below it: a pandemic phase selector (Pre-Pandemic / Acute Pandemic / Recovery / Post-Pandemic) using the official phase dates from the dataset. Selecting a phase overrides the period control.

**Requires:** T-DS-01, T-DS-05
**Spec refs:** FE-DSH-01
**AC:**
- Phase dates are hard-coded from the official dataset (not fetched)
- Selecting a phase sets the date range and disables the period control
- Selected period is passed as query params to all dashboard API calls

---

### T-DSH-02 · KPI cards + Monitor vitals strip
Seven KPI cards sourced from BE-API-20: Total spend, Waste value (M1), Waste rate (M2), Expiry loss (M3), Stockout events (M4), Items near expiry, Items below reorder. Each shows current value and change vs previous period (▲▼ with colour).

The top strip (Waste value, Waste rate, Stockout events) renders as the Monitor panel (T-DS-04). The remaining four render as standard cards (T-DS-03).

**Requires:** T-DS-03, T-DS-04, T-DS-05, T-DS-08, T-DSH-01
**Spec refs:** FE-DSH-02
**AC:**
- Values match BE-API-20 exactly — no client computation (FE-AC-05)
- Monitor strip uses dark surface; remaining cards use light surface
- Change vs previous period shown with correct direction indicator and colour

---

### T-DSH-03 · Waste breakdown chart
Recharts `BarChart`. Toggle buttons above: By reason / By category / By department. Bars sorted largest first. Bars coloured using the 6-step heatmap scale (highest waste = darkest teal). `DemoFooter` rendered under the chart.

**Requires:** T-DS-09, T-DSH-01
**Spec refs:** FE-DSH-03
**AC:**
- Toggle switches data series without remounting the chart
- Bars always sorted by value descending
- Heatmap colours applied from the AGENTS.md scale

---

### T-DSH-04 · Spend vs waste trend chart
Recharts `LineChart` with two lines (spend, waste value) over the selected period. `DemoFooter` rendered under the chart.

**Requires:** T-DS-09, T-DSH-01
**Spec refs:** FE-DSH-04
**AC:**
- Both lines rendered with correct colours (spend = neutral, waste = status-critical)
- X-axis labels formatted in Africa/Lagos time

---

### T-DSH-05 · Top 5 recommendations preview
Render five `RecommendationCard` components (T-REC-01) in a compact layout. "See all" link to `/recommendations`. Offline: shows cached cards with OfflineState banner.

**Requires:** T-REC-01, T-DS-06
**Spec refs:** FE-DSH-05, FE-DSH-06
**AC:**
- Shows exactly 5 cards (or fewer if < 5 exist)
- Offline shows last-cached cards with "As of `<time>`"

---

## Epic 9 — Recommendations (`/recommendations`)

### T-REC-01 · Recommendation card
Card layout: type icon (Lucide), title, estimated saving formatted with `formatKobo` (largest first), item name + department, generated date. Compact by default; expands on click to show explanation text + evidence table (key/value pairs from the evidence JSON).

**Requires:** T-DS-03, T-DS-08
**Spec refs:** FE-REC-01, FE-REC-02
**AC:**
- Saving formatted as ₦ with thousands separator
- Evidence table renders all key/value pairs from the evidence JSON
- Expand/collapse is accessible (keyboard + screen reader)

---

### T-REC-02 · Recommendation actions + filters
Admin sees "Done" and "Dismiss" buttons on each expanded card (call BE-API-26). Others see status label only. Filter bar: by status (Open / Done / Dismissed) and type. Admin sees "Re-analyse now" button (BE-API-27): shows an inline progress indicator, then refreshes the list.

**Requires:** T-REC-01, T-AUTH-03
**Spec refs:** FE-REC-03, FE-REC-04
**AC:**
- Viewer sees no action buttons (FE-AC-06)
- "Re-analyse" button is disabled while analysis is running
- List refreshes automatically when analysis completes

---

## Epic 10 — Analytics (`/analytics`)

### T-ANA-01 · Embedded analyst dashboard
Fetch `embed_url` from BE-API-31. Render in a full-width, full-height `<iframe>`. If offline: show `OfflineState` with a link back to `/dashboard` instead of the frame. If the frame fails to load within 15 s: show the same fallback with a "Retry" button. `DemoFooter` rendered below the frame.

**Requires:** T-DS-06, T-DS-09, T-AUTH-03
**Spec refs:** FE-ANA-01, FE-ANA-02, FE-ANA-03
**AC:**
- Offline shows the fallback message, not a broken or blank frame (FE-AC-07)
- 15 s timeout triggers the fallback automatically
- Retry re-fetches `embed_url` and re-renders the frame

---

## Epic 11 — Import (`/import`)

### T-IMP-01 · Source picker
Landing screen for `/import` (Admin only). Two large option cards: "Upload a file" and "Link your database". When offline: both options are disabled with the message "Import requires a connection." `RequireRole` guard applied.

**Requires:** T-DS-03, T-AUTH-03, T-DS-06
**Spec refs:** FE-IMP-05, PRD F7
**AC:**
- Both paths visible but disabled when offline
- Non-admin redirected away (FE-AC-06)

---

### T-IMP-02 · File upload wizard (4 steps)
Step 1: Drag-or-click file upload (CSV / XLSX / ODS, ≤ 5 MB). Call BE-API-28; show detected columns + first 20 rows in a preview table.
Step 2: Column mapping. One `<select>` per target field, auto-suggested by name matching. Required fields flagged until mapped.
Step 3: Validation preview. Call BE-API-29; show valid row count, invalid row count, and first 50 errors with row number + reason.
Step 4: Commit. Call BE-API-30; show import report (imported, rejected). Offer "Download rejected rows as CSV."

**Requires:** T-IMP-01
**Spec refs:** FE-IMP-01, FE-IMP-02, FE-IMP-03, FE-IMP-04
**AC:**
- File > 5 MB rejected client-side before upload
- Cannot proceed from step 2 until all required fields are mapped
- Import report shows the correct imported / rejected split (FE-AC-08)
- Rejected-rows CSV download works

---

### T-IMP-03 · Database link wizard (5 steps)
Step 1: Database type (PostgreSQL / MySQL), host, port, database name, username, password.
Step 2: "Test connection" button. Calls the backend; shows success (green) or error (red with reason). Cannot proceed if connection fails.
Step 3: Table picker. Backend returns list of tables; user picks the inventory/stock table.
Step 4: Column mapping (same UX as T-IMP-02 step 2).
Step 5: Sync interval (Hourly / Daily / Manual). "Connect" calls the backend to save the config. Shows first sync result.

**Requires:** T-IMP-01
**Spec refs:** PRD F7, PRD user flow #7
**AC:**
- Cannot advance past step 2 if connection test fails
- Sync interval is set and persisted (confirmed by backend)
- After connecting, user sees confirmation with "last synced" time and row counts

---

### T-IMP-04 · Connected systems (in `/settings`)
"Connected Systems" section in the Settings page (Admin only). Lists each active database connection: type, host, last synced time, rows imported last run, status pill (Active / Error). Actions per row: "Sync now", "Edit credentials", "Remove". Removing prompts a confirmation dialog.

**Requires:** T-IMP-03, T-SET-01
**Spec refs:** PRD F7
**AC:**
- Section only visible to Admin
- Status pill shows Error with a reason when the last sync failed
- Remove requires confirmation before calling the backend

---

## Epic 12 — Settings (`/settings`)

### T-SET-01 · Settings shell
Route-level guard: Admin sees all sections (Facility, Departments, Items, Suppliers, Users, Connected Systems). Logger and Viewer see only their profile (name, email, change password).

**Requires:** T-AUTH-03, T-DS-07
**Spec refs:** FE-SET-02, FE-NAV-10
**AC:**
- Logger and Viewer see profile only (FE-AC-06)
- Each Admin section is a distinct sub-page or accordion panel

---

### T-SET-02 · Departments management
List of departments with add, edit, deactivate. No hard delete. Deactivated departments still appear on historical events but are hidden from new-event forms.

**Requires:** T-SET-01
**Spec refs:** FE-SET-02
**AC:**
- Add/edit form validates: name required
- Deactivated department not selectable in log forms
- Deactivated indicator shown in list

---

### T-SET-03 · Item catalogue management
List of items with add, edit, deactivate. Item form fields per BE-DM-04: name, category (fixed select from spec), unit, reorder level, lead time (defaults to 7 days). No hard delete.

**Requires:** T-SET-01
**Spec refs:** FE-SET-03
**AC:**
- Category is a select, not a free-text field
- Lead time defaults to 7 on new items
- Deactivated items hidden from log forms but visible in history

---

### T-SET-04 · User management
List of users with role badge. Invite by email + role (Admin / Logger / Viewer). Deactivate. No hard delete. Admin cannot deactivate themselves.

**Requires:** T-SET-01, T-DS-02
**Spec refs:** FE-SET-02
**AC:**
- Invite sends the invite via BE-API (email handled by backend)
- Admin cannot deactivate their own account (button disabled with tooltip)
- Role badge uses correct status colours

---

## Dependency order (suggested build sequence)

```
T-SETUP-01
├── T-SETUP-02 → T-DS-01..09
├── T-SETUP-03 → T-DS-05
├── T-SETUP-04
├── T-SETUP-05 → T-SETUP-07 → T-SETUP-06
│
├── T-DS-07 (shell) → T-AUTH-01..06
│
├── T-OFF-01 → T-OFF-02, T-OFF-04, T-OFF-05
├── T-OFF-03
│
├── T-LOG-01..08
├── T-STK-01..02, T-FC-01
├── T-HIS-01..02
├── T-DSH-01..05
├── T-REC-01..02
├── T-ANA-01
├── T-IMP-01..04
└── T-SET-01..04
```
