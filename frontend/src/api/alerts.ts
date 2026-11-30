import { useQuery } from '@tanstack/react-query'
import { api } from './client'
import type { CursorPage } from './types'
import { DEMO } from '@/lib/demo'
import { DEMO_ALERTS } from '@/lib/demoData'

export type AlertType =
  | 'LOW_STOCK'
  | 'NEAR_EXPIRY'
  | 'WASTE_SPIKE'
  | 'CONNECTION_FAILING'
  | 'STOCK_CONFLICT'

export interface AlertOut {
  id: string
  type: AlertType
  item_id: string | null
  connection_id: string | null
  message: string
  is_read: boolean
  created_at: string
  updated_at: string
}

export interface AlertListParams {
  is_read?: boolean
  type?: AlertType
  limit?: number
  cursor?: string
}

export const alertsApi = {
  list: (params?: AlertListParams): Promise<CursorPage<AlertOut>> => {
    if (DEMO) {
      let alerts = DEMO_ALERTS.items as AlertOut[]
      if (params?.is_read !== undefined) alerts = alerts.filter(a => a.is_read === params.is_read)
      if (params?.type)                  alerts = alerts.filter(a => a.type === params.type)
      return Promise.resolve({ items: alerts, next_cursor: null })
    }
    const qs = new URLSearchParams()
    if (params?.is_read !== undefined) qs.set('is_read', String(params.is_read))
    if (params?.type)                  qs.set('type', params.type)
    if (params?.limit)                 qs.set('limit', String(params.limit))
    if (params?.cursor)                qs.set('cursor', params.cursor)
    const q = qs.toString()
    return api.get<CursorPage<AlertOut>>(`/alerts${q ? `?${q}` : ''}`)
  },
  markRead: (alertId: string): Promise<AlertOut> => {
    if (DEMO) {
      const alert = (DEMO_ALERTS.items as AlertOut[]).find(a => a.id === alertId) ?? DEMO_ALERTS.items[0] as AlertOut
      return Promise.resolve({ ...alert, is_read: true, updated_at: new Date().toISOString() })
    }
    return api.patch<AlertOut>(`/alerts/${alertId}`, { is_read: true })
  },
}

export function useUnreadAlertCount() {
  return useQuery({
    queryKey: ['alerts', 'unread'],
    queryFn: () => alertsApi.list({ is_read: false, limit: 50 }),
    staleTime: 1000 * 30,
    refetchInterval: 1000 * 60,
    select: (data) => data.items.length,
  })
}
