import { api } from './client'
import type { CursorPage } from './types'
import { DEMO } from '@/lib/demo'

export type Role = 'admin' | 'logger' | 'viewer'
export type InviteStatus = 'PENDING' | 'ACCEPTED' | 'EXPIRED' | 'REVOKED'

export interface FacilityOut {
  id: string
  name: string
  state: string | null
  lga: string | null
  timezone: string
  currency: string
  system_code: string | null
  created_at: string
}

export interface FacilityPatch {
  name?: string
  state?: string
  lga?: string
  system_code?: string
}

export interface UserOut {
  id: string
  facility_id: string
  full_name: string
  email: string
  role: Role
  is_active: boolean
  created_at: string
}

export interface UserPatch {
  role?: Role
  is_active?: boolean
}

export interface InviteStatusOut {
  id: string
  email: string
  role: Role
  full_name: string | null
  status: InviteStatus
  expires_at: string
  created_at: string
  accepted_at: string | null
  invited_by: string
}

// ─── Demo fixtures ────────────────────────────────────────────────────────────

const DEMO_FACILITY: FacilityOut = {
  id: 'facility-vastum-demo',
  name: 'Vastum General Hospital',
  state: 'Lagos',
  lga: 'Ikeja',
  timezone: 'Africa/Lagos',
  currency: 'NGN',
  system_code: 'VGH-001',
  created_at: '2026-01-01T00:00:00.000Z',
}

const DEMO_USERS: CursorPage<UserOut> = {
  data: [
    { id: 'user-demo', facility_id: 'facility-vastum-demo', full_name: 'Dr. Adaeze Okafor', email: 'demo@vastum.ng', role: 'admin', is_active: true, created_at: '2026-01-01T00:00:00.000Z' },
  ],
  next_cursor: null,
}

const DEMO_INVITES: CursorPage<InviteStatusOut> = {
  data: [],
  next_cursor: null,
}

// ─── API ──────────────────────────────────────────────────────────────────────

export const adminApi = {
  getFacility: (): Promise<FacilityOut> => {
    if (DEMO) return Promise.resolve(DEMO_FACILITY)
    return api.get<FacilityOut>('/facility')
  },

  patchFacility: (body: FacilityPatch): Promise<FacilityOut> => {
    if (DEMO) return Promise.resolve({ ...DEMO_FACILITY, ...body })
    return api.patch<FacilityOut>('/facility', body)
  },

  listUsers: (params?: { role?: Role; is_active?: boolean; limit?: number; cursor?: string }): Promise<CursorPage<UserOut>> => {
    if (DEMO) return Promise.resolve(DEMO_USERS)
    const qs = new URLSearchParams()
    if (params?.role !== undefined)      qs.set('role', params.role)
    if (params?.is_active !== undefined) qs.set('is_active', String(params.is_active))
    if (params?.limit)                   qs.set('limit', String(params.limit))
    if (params?.cursor)                  qs.set('cursor', params.cursor)
    const q = qs.toString()
    return api.get<CursorPage<UserOut>>(`/users${q ? `?${q}` : ''}`)
  },

  patchUser: (userId: string, body: UserPatch): Promise<UserOut> => {
    if (DEMO) return Promise.resolve({ ...DEMO_USERS.data[0], ...body })
    return api.patch<UserOut>(`/users/${userId}`, body)
  },

  listInvites: (params?: { status?: InviteStatus; limit?: number; cursor?: string }): Promise<CursorPage<InviteStatusOut>> => {
    if (DEMO) return Promise.resolve(DEMO_INVITES)
    const qs = new URLSearchParams()
    if (params?.status) qs.set('status', params.status)
    if (params?.limit)  qs.set('limit', String(params.limit))
    if (params?.cursor) qs.set('cursor', params.cursor)
    const q = qs.toString()
    return api.get<CursorPage<InviteStatusOut>>(`/users/invites${q ? `?${q}` : ''}`)
  },
}
