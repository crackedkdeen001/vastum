import { api } from './client'
import type { CursorPage } from './types'
import { DEMO } from '@/lib/demo'
import { DEMO_ITEMS } from '@/lib/demoData'

export type ItemCategory = 'drug' | 'consumable' | 'reagent' | 'equipment' | 'other'

export const ITEM_CATEGORIES: { value: ItemCategory; label: string }[] = [
  { value: 'drug',        label: 'Drug' },
  { value: 'consumable',  label: 'Consumable' },
  { value: 'reagent',     label: 'Reagent' },
  { value: 'equipment',   label: 'Equipment' },
  { value: 'other',       label: 'Other' },
]

export interface ItemIn {
  name: string
  category: ItemCategory
  base_unit: string
  pack_size?: number
  reorder_level?: number
  shelf_life_days?: number
  waste_weight_grams?: number
  lead_time_days?: number
  is_active?: boolean
}

export interface ItemOut {
  id: string
  facility_id: string
  name: string
  category: ItemCategory
  base_unit: string
  is_active: boolean
  version: number
  created_at: string
  updated_at: string
  pack_size: number | null
  reorder_level: number | null
  shelf_life_days: number | null
  waste_weight_grams: number | null
  lead_time_days: number
}

export interface ItemPatch {
  name?: string
  category?: ItemCategory
  base_unit?: string
  pack_size?: number
  reorder_level?: number
  shelf_life_days?: number
  waste_weight_grams?: number
  lead_time_days?: number
  version?: number
  is_active?: boolean
}

export interface ItemListParams {
  search?: string
  category?: ItemCategory
  limit?: number
  cursor?: string
}

export const itemsApi = {
  list: (params?: ItemListParams): Promise<CursorPage<ItemOut>> => {
    if (DEMO) {
      let items = DEMO_ITEMS.data as ItemOut[]
      if (params?.category) items = items.filter(it => it.category === params.category)
      if (params?.search) {
        const q = params.search.toLowerCase()
        items = items.filter(it => it.name.toLowerCase().includes(q))
      }
      return Promise.resolve({ data: items, next_cursor: null })
    }
    const qs = new URLSearchParams()
    if (params?.search)   qs.set('search', params.search)
    if (params?.category) qs.set('category', params.category)
    if (params?.limit)    qs.set('limit', String(params.limit))
    if (params?.cursor)   qs.set('cursor', params.cursor)
    const q = qs.toString()
    return api.get<CursorPage<ItemOut>>(`/items${q ? `?${q}` : ''}`)
  },
  create: (body: ItemIn): Promise<ItemOut> => {
    if (DEMO) return Promise.resolve({
      id: `item-new-${Date.now()}`, facility_id: 'facility-vastum-demo',
      name: body.name, category: body.category, base_unit: body.base_unit,
      is_active: body.is_active ?? true, version: 1,
      pack_size: body.pack_size ?? null, reorder_level: body.reorder_level ?? null,
      shelf_life_days: body.shelf_life_days ?? null, waste_weight_grams: body.waste_weight_grams ?? null,
      lead_time_days: body.lead_time_days ?? 7,
      created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
    })
    return api.post<ItemOut>('/items', body)
  },
  patch: (rowId: string, body: ItemPatch): Promise<ItemOut> => {
    if (DEMO) {
      const existing = (DEMO_ITEMS.data as ItemOut[]).find(it => it.id === rowId) ?? DEMO_ITEMS.data[0] as ItemOut
      return Promise.resolve({ ...existing, ...body, updated_at: new Date().toISOString() })
    }
    return api.patch<ItemOut>(`/items/${rowId}`, body)
  },
}
