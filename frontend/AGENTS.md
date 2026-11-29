## Design direction
"Clinical monitor": the hospital's stock is treated like a patient's vital signs. Light, airy, minimal clinical base with ONE dark "monitor" panel as the futuristic focal point. Lots of whitespace, hairline borders, a single teal accent, and color used only to mean status. No gradients (except the expiry track), no heavy shadows, no emoji, no medical-cross clichés.

## Colors
Light base (default):
- bg: #F4F7F7 (page)
- surface: #FFFFFF (cards)
- border: #E1E7E7; divider-subtle: #EEF2F2; border-strong (outline buttons): #D5DDDD
- ink (primary text, dark pills/buttons): #0B1215
- text-secondary: #3F4D4F
- text-muted: #5F6E70 (min contrast; never lighter for text)
- accent (brand teal): #0F766E; accent-hover: #115E59; accent-tint: #0F766E22

Monitor panel (dark surface used ONLY for the vitals strip):
- monitor-bg: #0B1215; monitor-border: #1E2A2B
- monitor-text: #E6EDED; monitor-secondary: #A9B6B7; monitor-muted: #8A9A9B
- monitor-accent: #2DD4BF (glow: box-shadow 0 0 12px #2DD4BF)

Status colors (only ever for meaning, never decoration):
- critical/stockout/<14 days: #DC2626 (text on white: #B91C1C); on dark: #F87171
- warning/near expiry/<30 days: #D97706 (text on white: #B45309); on dark: #FBBF24
- good/saved/on track: #0F766E on light; #4ADE80 on dark

Heatmap scale (high → low waste): #0F766E (white text), #5FA7A0, #8CC0BA, #B5D6D2, #D7E9E7, #EEF5F4 (ink text on all but the first)

## Typography (Google Fonts via `<link>` in index.html — NOT next/font; this is Vite)
- Display & numbers: "Space Grotesk" (300/400/500). Use for the logo wordmark, H1, and ALL metric figures. Always `font-variant-numeric: tabular-nums`.
- UI/body: "Plus Jakarta Sans" (400/500/600).
- Micro-labels & data codes: "JetBrains Mono" (400/500), 11px, uppercase, letter-spacing 0.06em (e.g. "SUPPLY HEALTH · NOVEMBER", "LIVE", batch IDs, day counts).

Scale:
- Hero number: 76px / weight 300 / line-height 0.95 / tracking -0.045em
- Hero sub-line: 34px / 400 / muted
- Monitor metric: 36px / 400 / tracking -0.03em
- Section title: 17–18px / 600 (Jakarta)
- Body: 14px (lead paragraphs 16px, line-height 1.6)
- Small: 12–13px

## Shape, spacing, effects
- Radii: cards & monitor panel 22px; heatmap cells 12px; buttons, nav and chips fully rounded (999px).
- Card: bg surface, 1px border, padding 24px, no shadow.
- Spacing: 4px base; section gap 28px; card grid gap 20px; page padding 24px 32px; content max-width 1360px, centered.
- Effects: only (a) the soft ring on status dots (0 0 0 4px <color>22) and (b) the teal glow on the monitor's LIVE dot. Nothing else glows.
- Icons: Lucide, 1.5px stroke.
- Touch targets ≥ 44px. Text contrast ≥ 4.5:1.

## Stack decisions (locked)
- Framework: React + TypeScript (Vite, `react-ts` template)
- Routing: React Router v7 (library mode — use `<Routes>`/`<Route>`/`<Link>`/`useNavigate` from react-router-dom; v6 declarative API still works in v7 library mode)
- Server state: TanStack Query
- Client/UI state: Zustand (persisted to localStorage for auth tokens)
- Local DB: Dexie.js (IndexedDB) — 7 stores: catalogue, batches, stock_snapshot, events, outbox, cache, meta
- Forms: React Hook Form + Zod
- Charts: Recharts
- Icons: Lucide React (1.5px stroke — matches design spec)
- Dates: date-fns + date-fns-tz (UTC storage, Africa/Lagos display)
- PWA: vite-plugin-pwa + Workbox
- Token storage: localStorage (httpOnly cookies rejected — breaks offline auth)

## Auth decisions
- Register = Admin only (creates the facility); Loggers/Viewers are invited by Admin
- Role-based redirect on login: Admin/Viewer → /dashboard; Logger → /log
- Silent token refresh on 401 and on browser `online` event
- Sign-out blocked (with warning dialog) if outbox has PENDING events
- Sign-out clears all 7 Dexie stores + localStorage tokens

## Key rules (from spec — enforce always)
- NEVER compute business numbers on the client (FE-0-09). Only exception: optimistic on-hand estimate in sync/optimistic.ts
- Money: always received as kobo (integer), always displayed as ₦ via `formatKobo()`. Never display raw kobo.
- Dates: always stored UTC, always displayed in Africa/Lagos time via `formatDate()`.
- Monitor panel (dark surface) is used ONLY for the KPI vitals strip on /dashboard. Nowhere else.
- Status colours are ONLY for meaning, never decoration.
- VITE_DEMO_MODE=true renders the synthetic data footer on dashboard, recommendations, analytics, and under every chart (FE-0-10).

## F7 — Import (MVP scope)
Two paths, both MVP:
1. File upload: CSV/XLSX/ODS with column mapping (4-step wizard)
2. Database link: PostgreSQL or MySQL, read-only credentials, scheduled sync (5-step wizard)
Connectors beyond PostgreSQL/MySQL are Post-MVP.
Both paths require a live connection (disabled with explanation when offline).
"Connected Systems" section in /settings shows active DB links with sync status.

## Implementation plan
Full ticket list with IDs, spec refs, and ACs: see TICKETS.md