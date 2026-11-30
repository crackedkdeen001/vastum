import { api } from './client'
import type { CursorPage } from './types'
import { DEMO } from '@/lib/demo'
import { DEMO_SUPPLIERS } from '@/lib/demoData'

export interface SupplierIn {
  name: string
  phone?: string
  is_active?: boolean
}

export interface SupplierOut {
  id: string
  facility_id: string
  name: string
  phone: string | null
  is_active: boolean
  version: number
  created_at: string
  updated_at: string
}

export interface SupplierPatch {
  name?: string
  phone?: string
  version?: number
  is_active?: boolean
}

export const suppliersApi = {
  list: (params?: { limit?: number; cursor?: string }): Promise<CursorPage<SupplierOut>> => {
    if (DEMO) return Promise.resolve(DEMO_SUPPLIERS)
    const qs = new URLSearchParams()
    if (params?.limit) qs.set('limit', String(params.limit))
    if (params?.cursor) qs.set('cursor', params.cursor)
    const q = qs.toString()
    return api.get<CursorPage<SupplierOut>>(`/suppliers${q ? `?${q}` : ''}`)
  },
  create: (body: SupplierIn): Promise<SupplierOut> => {
    if (DEMO) return Promise.resolve({
      id: `supp-new-${Date.now()}`, facility_id: 'facility-vastum-demo',
      name: body.name, phone: body.phone ?? null,
      is_active: body.is_active ?? true,
      version: 1, created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
    })
    return api.post<SupplierOut>('/suppliers', body)
  },
  patch: (rowId: string, body: SupplierPatch): Promise<SupplierOut> => {
    if (DEMO) {
      const existing = DEMO_SUPPLIERS.items.find(s => s.id === rowId) ?? DEMO_SUPPLIERS.items[0]
      return Promise.resolve({ ...existing, ...body, updated_at: new Date().toISOString() })
    }
    return api.patch<SupplierOut>(`/suppliers/${rowId}`, body)
  },
}
