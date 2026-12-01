import { useQuery } from '@tanstack/react-query'
import { analyticsApi, type SummaryOut } from '@/api/analytics'
import { DEMO } from '@/lib/demo'
import { MOCK_KPI, MOCK_CHARTS, type KpiData, type KpiMetric, type ChartData } from './mock'

export interface DateRange { from: string; to: string }

function summaryToKpi(s: SummaryOut): KpiData {
  const m = (value: number, unit: KpiMetric['unit'], betterWhenDown: boolean): KpiMetric => ({
    value, changePct: 0, betterWhenDown, unit,
  })
  return {
    totalSpend:        m(s.total_spend_kobo,    'kobo',    false),
    wasteValue:        m(s.waste_value_kobo,    'kobo',    true),
    wasteRate:         m(s.waste_rate * 100,    'percent', true),
    expiryLoss:        m(s.expiry_loss_kobo,    'kobo',    true),
    stockoutEvents:    m(s.stockout_events,     'count',   true),
    itemsNearExpiry:   m(s.items_near_expiry,   'count',   true),
    itemsBelowReorder: m(s.items_below_reorder, 'count',   true),
  }
}

export function useDashboardKpis(dateRange: DateRange) {
  return useQuery({
    queryKey: ['dashboard-kpis', dateRange],
    queryFn: async (): Promise<KpiData> => {
      if (DEMO) return MOCK_KPI
      const summary = await analyticsApi.summary(dateRange.from, dateRange.to)
      return summaryToKpi(summary)
    },
    staleTime: 1000 * 60 * 5,
  })
}

export function useDashboardCharts(dateRange: DateRange) {
  return useQuery({
    queryKey: ['dashboard-charts', dateRange],
    queryFn: async (): Promise<ChartData> => {
      if (DEMO) return MOCK_CHARTS
      const [reason, category, dept, trend] = await Promise.all([
        analyticsApi.waste(dateRange.from, dateRange.to, 'reason'),
        analyticsApi.waste(dateRange.from, dateRange.to, 'category'),
        analyticsApi.waste(dateRange.from, dateRange.to, 'department'),
        analyticsApi.trend(dateRange.from, dateRange.to, 'month'),
      ])
      return {
        wasteByReason:   reason.data.map(r   => ({ name: r.label, value: r.value_kobo / 100 })),
        wasteByCategory: category.data.map(r => ({ name: r.label, value: r.value_kobo / 100 })),
        wasteByDept:     dept.data.map(r     => ({ name: r.label, value: r.value_kobo / 100 })),
        trend: trend.data.map(r => ({
          month: new Date(r.period).toLocaleString('en', { month: 'short' }),
          spend: r.spend_kobo / 100,
          waste: r.waste_value_kobo / 100,
        })),
      }
    },
    staleTime: 1000 * 60 * 5,
  })
}
