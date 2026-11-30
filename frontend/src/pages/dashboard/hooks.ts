import { useQuery } from '@tanstack/react-query'
import { MOCK_KPI, MOCK_CHARTS } from './mock'

export interface DateRange { from: string; to: string }

export function useDashboardKpis(dateRange: DateRange) {
  return useQuery({
    queryKey: ['dashboard-kpis', dateRange],
    // TODO: replace with api.get(`/dashboard/kpis?from=${dateRange.from}&to=${dateRange.to}`)
    queryFn: () => Promise.resolve(MOCK_KPI),
    staleTime: 1000 * 60 * 5,
  })
}

export function useDashboardCharts(dateRange: DateRange) {
  return useQuery({
    queryKey: ['dashboard-charts', dateRange],
    // TODO: replace with api.get(`/dashboard/charts?from=${dateRange.from}&to=${dateRange.to}`)
    queryFn: () => Promise.resolve(MOCK_CHARTS),
    staleTime: 1000 * 60 * 5,
  })
}
