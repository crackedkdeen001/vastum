import { api } from './client'
import type { CursorPage } from './types'
import type { ItemCategory } from './items'
import { DEMO } from '@/lib/demo'
import { DEMO_STOCK } from '@/lib/demoData'

export interface StockRow {
  item_id: string
  name: string
  category: string
  base_unit: string
  is_active: boolean
  on_hand: number
  reorder_level: number | null
  below_reorder: boolean
  earliest_expiry: string | null
  value_kobo: number
}

export interface BatchRow {
  batch_id: string
  batch_number: string
  expiry_date: string | null
  days_to_expiry: number | null
  on_hand: number
  unit_cost_kobo: number
  value_kobo: number
  received_at: string
}

export interface StockListParams {
  item_id?: string
  category?: ItemCategory
  department_id?: string
  below_reorder?: boolean
  limit?: number
  cursor?: string
}

export const stockApi = {
  list: (params?: StockListParams): Promise<CursorPage<StockRow>> => {
    if (DEMO) {
      let rows = DEMO_STOCK.data as StockRow[]
      if (params?.category) rows = rows.filter(r => r.category === params.category)
      if (params?.below_reorder) rows = rows.filter(r => r.below_reorder)
      if (params?.item_id) rows = rows.filter(r => r.item_id === params.item_id)
      return Promise.resolve({ data: rows, next_cursor: null })
    }
    const qs = new URLSearchParams()
    if (params?.item_id)              qs.set('item_id', params.item_id)
    if (params?.category)             qs.set('category', params.category)
    if (params?.department_id)        qs.set('department_id', params.department_id)
    if (params?.below_reorder !== undefined) qs.set('below_reorder', String(params.below_reorder))
    if (params?.limit)                qs.set('limit', String(params.limit))
    if (params?.cursor)               qs.set('cursor', params.cursor)
    const q = qs.toString()
    return api.get<CursorPage<StockRow>>(`/stock${q ? `?${q}` : ''}`)
  },

  batches: (itemId: string, params?: { limit?: number; cursor?: string }): Promise<CursorPage<BatchRow>> => {
    if (DEMO) return Promise.resolve({ data: [], next_cursor: null })
    const qs = new URLSearchParams()
    if (params?.limit)  qs.set('limit', String(params.limit))
    if (params?.cursor) qs.set('cursor', params.cursor)
    const q = qs.toString()
    return api.get<CursorPage<BatchRow>>(`/stock/${itemId}/batches${q ? `?${q}` : ''}`)
  },
}
