import { api } from './client'
import type { CursorPage } from './types'
import { DEMO } from '@/lib/demo'
import { DEMO_EVENTS } from '@/lib/demoData'

export type EventType = 'STOCK_IN' | 'USAGE' | 'WASTE' | 'COUNT_ADJUST' | 'TRANSFER' | 'REVERSAL'
export type WasteReason = 'EXPIRED' | 'DAMAGED' | 'SPOILED' | 'LOST' | 'OVERSTOCK_DISPOSAL'
export type EventStatus = 'ACCEPTED' | 'REJECTED'

export interface EventIn {
  id: string
  type: EventType
  item_id: string
  quantity: number
  occurred_at: string
  batch_id?: string
  department_id?: string
  to_department_id?: string
  waste_reason?: WasteReason
  reverses_event_id?: string
  note?: string
  client_device_id?: string
  batch_number?: string
  expiry_date?: string
  unit_cost_kobo?: number
  supplier_id?: string
}

export interface EventOut {
  id: string
  facility_id: string
  type: EventType
  item_id: string
  batch_id: string | null
  quantity: number
  department_id: string | null
  to_department_id: string | null
  waste_reason: WasteReason | null
  reverses_event_id: string | null
  delta_sign: number | null
  group_id: string | null
  note: string | null
  occurred_at: string
  recorded_at: string
  user_id: string
  source: string
  client_device_id: string | null
  status: EventStatus
  reject_reason: string | null
  warnings: string[]
  clock_skew: boolean
  waste_value_kobo: number | null
}

export interface BulkResult {
  id: string | null
  status: EventStatus
  reject_reason: string | null
}

export interface BulkOut {
  results: BulkResult[]
}

export interface EventListParams {
  item_id?: string
  department_id?: string
  type?: EventType
  from?: string
  to?: string
  user_id?: string
  status?: EventStatus
  limit?: number
  cursor?: string
}

const DELTA: Record<EventType, number> = {
  STOCK_IN: 1, USAGE: -1, WASTE: -1, COUNT_ADJUST: 1, TRANSFER: -1, REVERSAL: 1,
}

interface EventsOut { events: EventOut[] }

export const eventsApi = {
  create: (body: EventIn): Promise<EventOut> => {
    if (DEMO) return Promise.resolve({
      id: body.id, facility_id: 'facility-vastum-demo', type: body.type,
      item_id: body.item_id, batch_id: null, quantity: body.quantity,
      department_id: body.department_id ?? null,
      to_department_id: body.to_department_id ?? null,
      waste_reason: (body.waste_reason as WasteReason | undefined) ?? null,
      reverses_event_id: null, delta_sign: DELTA[body.type], group_id: null,
      note: body.note ?? null, occurred_at: body.occurred_at,
      recorded_at: new Date().toISOString(), user_id: 'user-demo',
      source: 'web', client_device_id: null,
      status: 'ACCEPTED', reject_reason: null, warnings: [], clock_skew: false,
      waste_value_kobo: null,
    })
    return api.post<EventsOut>('/events', body).then(r => r.events[0])
  },

  list: (params?: EventListParams): Promise<CursorPage<EventOut>> => {
    if (DEMO) {
      let evs = DEMO_EVENTS.data as EventOut[]
      if (params?.type)   evs = evs.filter(e => e.type === params.type)
      if (params?.from)   evs = evs.filter(e => e.occurred_at >= params.from!)
      if (params?.to)     evs = evs.filter(e => e.occurred_at <= params.to! + 'T23:59:59Z')
      if (params?.item_id) evs = evs.filter(e => e.item_id === params.item_id)
      const page = evs.slice(0, params?.limit ?? 50)
      return Promise.resolve({ data: page, next_cursor: null })
    }
    const qs = new URLSearchParams()
    if (params?.item_id)       qs.set('item_id', params.item_id)
    if (params?.department_id) qs.set('department_id', params.department_id)
    if (params?.type)          qs.set('type', params.type)
    if (params?.from)          qs.set('from', params.from)
    if (params?.to)            qs.set('to', params.to)
    if (params?.user_id)       qs.set('user_id', params.user_id)
    if (params?.status)        qs.set('status', params.status)
    if (params?.limit)         qs.set('limit', String(params.limit))
    if (params?.cursor)        qs.set('cursor', params.cursor)
    const q = qs.toString()
    return api.get<CursorPage<EventOut>>(`/events${q ? `?${q}` : ''}`)
  },

  bulk: (events: EventIn[]): Promise<BulkOut> => {
    if (DEMO) return Promise.resolve({
      results: events.map(e => ({ id: e.id, status: 'ACCEPTED' as EventStatus, reject_reason: null })),
    })
    return api.post<BulkOut>('/events/bulk', { events })
  },

  reverse: (eventId: string, note: string): Promise<EventOut> => {
    if (DEMO) {
      const original = (DEMO_EVENTS.data as EventOut[]).find(e => e.id === eventId)
      return Promise.resolve({
        id: `ev-rev-${Date.now()}`, facility_id: 'facility-vastum-demo',
        type: 'REVERSAL', item_id: original?.item_id ?? '',
        batch_id: null, quantity: original?.quantity ?? 0,
        department_id: original?.department_id ?? null, to_department_id: null,
        waste_reason: null, reverses_event_id: eventId,
        delta_sign: 1, group_id: null, note,
        occurred_at: new Date().toISOString(), recorded_at: new Date().toISOString(),
        user_id: 'user-demo', source: 'web', client_device_id: null,
        status: 'ACCEPTED', reject_reason: null, warnings: [], clock_skew: false,
        waste_value_kobo: null,
      })
    }
    return api.post<EventOut>(`/events/${eventId}/reverse`, { note })
  },
}
