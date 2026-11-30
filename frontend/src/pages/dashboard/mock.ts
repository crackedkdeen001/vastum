// Temporary mock data — replace query functions in hooks.ts when BE delivers endpoints

export interface KpiMetric {
  value: number
  changePct: number       // 0.12 = +12%, -0.08 = -8%
  betterWhenDown: boolean // true → decrease is good (waste, stockouts); false → increase is good (spend = neutral)
  unit: 'kobo' | 'percent' | 'count'
}

export interface KpiData {
  totalSpend: KpiMetric
  wasteValue: KpiMetric
  wasteRate: KpiMetric
  expiryLoss: KpiMetric
  stockoutEvents: KpiMetric
  itemsNearExpiry: KpiMetric
  itemsBelowReorder: KpiMetric
}

export interface WasteDataPoint {
  name: string
  value: number // Naira
}

export interface TrendDataPoint {
  month: string
  spend: number // Naira
  waste: number // Naira
}

export interface ChartData {
  wasteByReason: WasteDataPoint[]
  wasteByCategory: WasteDataPoint[]
  wasteByDept: WasteDataPoint[]
  trend: TrendDataPoint[]
}

// ─── Mock KPIs (values realistic for a mid-size Nigerian hospital) ─────────────

export const MOCK_KPI: KpiData = {
  totalSpend:        { value: 3_282_830_000, changePct:  0.08, betterWhenDown: false, unit: 'kobo'    },
  wasteValue:        { value:    85_000_000, changePct: -0.12, betterWhenDown: true,  unit: 'kobo'    },
  wasteRate:         { value: 3.6,           changePct:  0.20, betterWhenDown: true,  unit: 'percent' },
  expiryLoss:        { value:    24_000_000, changePct: -0.15, betterWhenDown: true,  unit: 'kobo'    },
  stockoutEvents:    { value: 12,            changePct:  0.33, betterWhenDown: true,  unit: 'count'   },
  itemsNearExpiry:   { value: 8,             changePct: -0.20, betterWhenDown: true,  unit: 'count'   },
  itemsBelowReorder: { value: 44,            changePct:  0.10, betterWhenDown: true,  unit: 'count'   },
}

// ─── Mock chart data ──────────────────────────────────────────────────────────

export const MOCK_CHARTS: ChartData = {
  wasteByReason: [
    { name: 'Expired',            value: 34_000_000 },
    { name: 'Damaged',            value: 18_000_000 },
    { name: 'Overstock disposal', value: 15_000_000 },
    { name: 'Spoiled',            value: 12_000_000 },
    { name: 'Lost',               value:  6_000_000 },
  ],
  wasteByCategory: [
    { name: 'Drugs',         value: 42_000_000 },
    { name: 'Consumables',   value: 21_000_000 },
    { name: 'Equipment',     value: 15_000_000 },
    { name: 'Reagents',      value:  7_000_000 },
  ],
  wasteByDept: [
    { name: 'Pharmacy',   value: 28_000_000 },
    { name: 'ICU',        value: 22_000_000 },
    { name: 'Surgery',    value: 16_000_000 },
    { name: 'Outpatient', value: 12_000_000 },
    { name: 'Emergency',  value:  7_000_000 },
  ],
  trend: [
    { month: 'Dec', spend: 285_000_000, waste: 9_200_000 },
    { month: 'Jan', spend: 302_000_000, waste: 8_800_000 },
    { month: 'Feb', spend: 318_000_000, waste: 8_100_000 },
    { month: 'Mar', spend: 295_000_000, waste: 7_900_000 },
    { month: 'Apr', spend: 328_000_000, waste: 8_500_000 },
    { month: 'May', spend: 342_000_000, waste: 8_300_000 },
    { month: 'Jun', spend: 311_000_000, waste: 7_600_000 },
    { month: 'Jul', spend: 298_000_000, waste: 7_200_000 },
    { month: 'Aug', spend: 335_000_000, waste: 8_100_000 },
    { month: 'Sep', spend: 322_000_000, waste: 7_800_000 },
    { month: 'Oct', spend: 298_000_000, waste: 8_600_000 },
    { month: 'Nov', spend: 328_000_000, waste: 8_500_000 },
  ],
}

// ─── Pandemic phase date ranges ───────────────────────────────────────────────
// TODO: confirm exact dates with DA

export const PHASES = [
  { id: 'pre',      label: 'Pre-Pandemic',   from: '2018-01-01', to: '2020-02-29' },
  { id: 'acute',    label: 'Acute Pandemic', from: '2020-03-01', to: '2021-06-30' },
  { id: 'recovery', label: 'Recovery',       from: '2021-07-01', to: '2022-12-31' },
  { id: 'post',     label: 'Post-Pandemic',  from: '2023-01-01', to: '2025-11-30' },
] as const

export type PhaseId = (typeof PHASES)[number]['id']

// ─── Analytics page data ──────────────────────────────────────────────────────

export interface PhaseMetric {
  phase: string
  spend: number  // ₦ millions
  waste: number  // ₦ millions
  wasteRate: number  // percentage
}

export const PHASE_METRICS: PhaseMetric[] = [
  { phase: 'Pre-Pandemic',   spend: 285.0, waste:  7.1, wasteRate: 2.5 },
  { phase: 'Acute Pandemic', spend: 420.0, waste: 28.6, wasteRate: 6.8 },
  { phase: 'Recovery',       spend: 380.0, waste: 19.0, wasteRate: 5.0 },
  { phase: 'Post-Pandemic',  spend: 310.0, waste:  9.6, wasteRate: 3.1 },
]

export interface TopWastedItem {
  name: string
  waste: number  // ₦ thousands
}

export const TOP_WASTED_ITEMS: TopWastedItem[] = [
  { name: 'Artesunate 60mg Inj.',    waste: 18_500 },
  { name: 'Ceftriaxone 1g Inj.',     waste: 15_200 },
  { name: 'N95 Face Mask',            waste: 12_800 },
  { name: 'Surgical Gloves',          waste: 11_400 },
  { name: 'Blood Glucose Strips',     waste:  9_600 },
  { name: 'Metronidazole 400mg',      waste:  8_300 },
  { name: 'ORS Sachets',              waste:  7_100 },
  { name: 'Malaria RDT Kit',          waste:  5_900 },
]
