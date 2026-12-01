import { api } from './client'
import { DEMO } from '@/lib/demo'

export type WasteGroup = 'reason' | 'category' | 'department' | 'item' | 'month'
export type Interval = 'week' | 'month'

export interface SummaryOut {
  from: string
  to: string
  total_spend_kobo: number
  waste_value_kobo: number
  usage_value_kobo: number
  waste_rate: number        // 0–1 fraction
  expiry_loss_kobo: number
  stockout_events: number
  items_near_expiry: number
  items_below_reorder: number
}

export interface WasteRow {
  key: string | null
  label: string
  quantity: number
  value_kobo: number
}

export interface WasteOut {
  from: string
  to: string
  group_by: WasteGroup
  data: WasteRow[]
}

export interface TrendRow {
  period: string   // YYYY-MM-DD
  spend_kobo: number
  waste_value_kobo: number
}

export interface TrendOut {
  from: string
  to: string
  interval: Interval
  data: TrendRow[]
}

export interface ExpiryRiskRow {
  batch_id: string
  batch_number: string
  item_id: string
  item_name: string
  category: string
  expiry_date: string
  days_to_expiry: number
  is_expired: boolean
  on_hand: number
  unit_cost_kobo: number
  projected_use_before_expiry: number
  at_risk_qty: number
  at_risk_value_kobo: number
}

export interface ExpiryRiskOut {
  days: number
  total_at_risk_value_kobo: number
  data: ExpiryRiskRow[]
}

export interface DashboardConfig {
  embed_url: string | null
}

// ─── Demo fixtures ────────────────────────────────────────────────────────────

const DEMO_SUMMARY: SummaryOut = {
  from: '2026-09-01', to: '2026-11-30',
  total_spend_kobo:    3_282_830_000,
  waste_value_kobo:       85_000_000,
  usage_value_kobo:    3_197_830_000,
  waste_rate: 0.036,
  expiry_loss_kobo:       24_000_000,
  stockout_events: 12,
  items_near_expiry: 4,
  items_below_reorder: 5,
}

const DEMO_WASTE_REASON: WasteOut = {
  from: '2026-09-01', to: '2026-11-30', group_by: 'reason',
  data: [
    { key: 'EXPIRED',            label: 'Expired',            quantity: 142, value_kobo: 3_400_000_000 },
    { key: 'DAMAGED',            label: 'Damaged',            quantity:  88, value_kobo: 1_800_000_000 },
    { key: 'OVERSTOCK_DISPOSAL', label: 'Overstock disposal', quantity:  61, value_kobo: 1_500_000_000 },
    { key: 'SPOILED',            label: 'Spoiled',            quantity:  47, value_kobo: 1_200_000_000 },
    { key: 'LOST',               label: 'Lost',               quantity:  22, value_kobo:   600_000_000 },
  ],
}

const DEMO_WASTE_CATEGORY: WasteOut = {
  from: '2026-09-01', to: '2026-11-30', group_by: 'category',
  data: [
    { key: 'drug',       label: 'Drugs',       quantity: 180, value_kobo: 4_200_000_000 },
    { key: 'consumable', label: 'Consumables', quantity: 110, value_kobo: 2_100_000_000 },
    { key: 'equipment',  label: 'Equipment',   quantity:  40, value_kobo: 1_500_000_000 },
    { key: 'reagent',    label: 'Reagents',    quantity:  30, value_kobo:   700_000_000 },
  ],
}

const DEMO_WASTE_DEPT: WasteOut = {
  from: '2026-09-01', to: '2026-11-30', group_by: 'department',
  data: [
    { key: null, label: 'Pharmacy',   quantity: 120, value_kobo: 2_800_000_000 },
    { key: null, label: 'ICU',        quantity:  90, value_kobo: 2_200_000_000 },
    { key: null, label: 'Surgery',    quantity:  70, value_kobo: 1_600_000_000 },
    { key: null, label: 'Outpatient', quantity:  55, value_kobo: 1_200_000_000 },
    { key: null, label: 'Emergency',  quantity:  25, value_kobo:   700_000_000 },
  ],
}

const DEMO_TREND: TrendOut = {
  from: '2025-12-01', to: '2026-11-30', interval: 'month',
  data: [
    { period: '2025-12-01', spend_kobo: 28_500_000_000, waste_value_kobo: 920_000_000 },
    { period: '2026-01-01', spend_kobo: 30_200_000_000, waste_value_kobo: 880_000_000 },
    { period: '2026-02-01', spend_kobo: 31_800_000_000, waste_value_kobo: 810_000_000 },
    { period: '2026-03-01', spend_kobo: 29_500_000_000, waste_value_kobo: 790_000_000 },
    { period: '2026-04-01', spend_kobo: 32_800_000_000, waste_value_kobo: 850_000_000 },
    { period: '2026-05-01', spend_kobo: 34_200_000_000, waste_value_kobo: 830_000_000 },
    { period: '2026-06-01', spend_kobo: 31_100_000_000, waste_value_kobo: 760_000_000 },
    { period: '2026-07-01', spend_kobo: 29_800_000_000, waste_value_kobo: 720_000_000 },
    { period: '2026-08-01', spend_kobo: 33_500_000_000, waste_value_kobo: 810_000_000 },
    { period: '2026-09-01', spend_kobo: 32_200_000_000, waste_value_kobo: 780_000_000 },
    { period: '2026-10-01', spend_kobo: 29_800_000_000, waste_value_kobo: 860_000_000 },
    { period: '2026-11-01', spend_kobo: 32_800_000_000, waste_value_kobo: 850_000_000 },
  ],
}

const POWERBI_FALLBACK =
  'https://app.powerbi.com/reportEmbed?reportId=286f9b02-57ae-4def-afb9-f4de25ee09e5&autoAuth=true&ctid=6bf8e309-cc71-4eb5-ba74-acf0a6e08ed8'

// ─── API ──────────────────────────────────────────────────────────────────────

function qs(params: Record<string, string>): string {
  const s = new URLSearchParams(params).toString()
  return s ? `?${s}` : ''
}

export const analyticsApi = {
  summary: (from: string, to: string): Promise<SummaryOut> => {
    if (DEMO) return Promise.resolve(DEMO_SUMMARY)
    return api.get<SummaryOut>(`/analytics/summary${qs({ from, to })}`)
  },

  waste: (from: string, to: string, group_by: WasteGroup): Promise<WasteOut> => {
    if (DEMO) {
      const map = { reason: DEMO_WASTE_REASON, category: DEMO_WASTE_CATEGORY, department: DEMO_WASTE_DEPT, item: DEMO_WASTE_REASON, month: DEMO_WASTE_REASON }
      return Promise.resolve(map[group_by] ?? DEMO_WASTE_REASON)
    }
    return api.get<WasteOut>(`/analytics/waste${qs({ from, to, group_by })}`)
  },

  trend: (from: string, to: string, interval: Interval): Promise<TrendOut> => {
    if (DEMO) return Promise.resolve(DEMO_TREND)
    return api.get<TrendOut>(`/analytics/trend${qs({ from, to, interval })}`)
  },

  expiryRisk: (days: 30 | 60 | 90): Promise<ExpiryRiskOut> => {
    if (DEMO) return Promise.resolve({ days, total_at_risk_value_kobo: 0, data: [] })
    return api.get<ExpiryRiskOut>(`/analytics/expiry-risk${qs({ days: String(days) })}`)
  },

  dashboardConfig: (): Promise<DashboardConfig> => {
    if (DEMO) return Promise.resolve({ embed_url: POWERBI_FALLBACK })
    return api.get<DashboardConfig>('/config/dashboard')
  },
}
