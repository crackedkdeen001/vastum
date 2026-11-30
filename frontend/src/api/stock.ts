import { api } from './client'
import type { CursorPage } from './types'
import type { ItemCategory } from './items'
import { DEMO } from '@/lib/demo'
import { DEMO_STOCK, DEMO_ITEMS } from '@/lib/demoData'

export interface StockRow {
  item_id: string
  on_hand: number
  value_kobo: number
  earliest_expiry: string | null
}

export interface BatchRow {
  batch_id: string
  item_id: string
  on_hand: number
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
      let rows = DEMO_STOCK.items as StockRow[]
      if (params?.category) {
        const ids = new Set(DEMO_ITEMS.items.filter(it => it.category === params.category).map(it => it.id))
        rows = rows.filter(r => ids.has(r.item_id))
      }
      if (params?.below_reorder) {
        const itemMap = new Map(DEMO_ITEMS.items.map(it => [it.id, it]))
        rows = rows.filter(r => {
          const item = itemMap.get(r.item_id)
          return item?.reorder_level != null && r.on_hand <= item.reorder_level
        })
      }
      if (params?.item_id) rows = rows.filter(r => r.item_id === params.item_id)
      return Promise.resolve({ items: rows, next_cursor: null })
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
    if (DEMO) return Promise.resolve({ items: [], next_cursor: null })
    const qs = new URLSearchParams()
    if (params?.limit)  qs.set('limit', String(params.limit))
    if (params?.cursor) qs.set('cursor', params.cursor)
    const q = qs.toString()
    return api.get<CursorPage<BatchRow>>(`/stock/${itemId}/batches${q ? `?${q}` : ''}`)
  },
}
