import { api } from './client'
import type { CursorPage } from './types'
import { DEMO } from '@/lib/demo'
import { DEMO_DEPARTMENTS, DID } from '@/lib/demoData'

export interface DepartmentIn {
  name: string
  is_active?: boolean
}

export interface DepartmentOut {
  id: string
  facility_id: string
  name: string
  is_active: boolean
  version: number
  created_at: string
  updated_at: string
}

export interface DepartmentPatch {
  name?: string
  is_active?: boolean
  version?: number
}

function buildQs(params: Record<string, string | number | boolean | undefined>): string {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined) qs.set(k, String(v))
  }
  const s = qs.toString()
  return s ? `?${s}` : ''
}

export const departmentsApi = {
  list: (params?: { limit?: number; cursor?: string }): Promise<CursorPage<DepartmentOut>> => {
    if (DEMO) return Promise.resolve(DEMO_DEPARTMENTS)
    return api.get<CursorPage<DepartmentOut>>(`/departments${buildQs({ ...params })}`)
  },
  create: (body: DepartmentIn): Promise<DepartmentOut> => {
    if (DEMO) return Promise.resolve({
      id: `dept-new-${Date.now()}`, facility_id: 'facility-vastum-demo',
      name: body.name, is_active: body.is_active ?? true,
      version: 1, created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
    })
    return api.post<DepartmentOut>('/departments', body)
  },
  patch: (rowId: string, body: DepartmentPatch): Promise<DepartmentOut> => {
    if (DEMO) {
      const existing = DEMO_DEPARTMENTS.items.find(d => d.id === rowId) ?? DEMO_DEPARTMENTS.items[0]
      return Promise.resolve({ ...existing, ...body, updated_at: new Date().toISOString() })
    }
    return api.patch<DepartmentOut>(`/departments/${rowId}`, body)
  },
}

export { DID }
