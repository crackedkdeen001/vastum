import { api } from './client'
import type { DepartmentOut } from './departments'
import type { ItemOut } from './items'
import type { SupplierOut } from './suppliers'
import type { EventOut, EventIn, BulkResult } from './events'
import { DEMO } from '@/lib/demo'
import { DEMO_PULL } from '@/lib/demoData'

export interface StockSnapshotRow {
  item_id: string
  on_hand: number
  value_kobo: number
  earliest_expiry: string | null
}

export interface BatchSnapshotRow {
  batch_id: string
  item_id: string
  on_hand: number
}

export interface BatchSyncOut {
  batch_id: string
  item_id: string
  on_hand: number
}

export interface PullOut {
  items: ItemOut[]
  departments: DepartmentOut[]
  suppliers: SupplierOut[]
  batches: BatchSyncOut[]
  stock_events: EventOut[]
  stock_snapshot: StockSnapshotRow[] | null
  batch_snapshot: BatchSnapshotRow[] | null
  recommendations: unknown[] | null
  cursor: string
  next_cursor: string | null
}

export interface PushOut {
  results: BulkResult[]
}

export const syncApi = {
  push: (deviceId: string, events: EventIn[]): Promise<PushOut> => {
    if (DEMO) return Promise.resolve({
      results: events.map(e => ({ id: e.id, status: 'ACCEPTED' as const, reject_reason: null })),
    })
    return api.post<PushOut>('/sync/push', { device_id: deviceId, events })
  },

  pull: (_since?: string): Promise<PullOut> => {
    if (DEMO) return Promise.resolve(DEMO_PULL as PullOut)
    const qs = _since ? `?since=${encodeURIComponent(_since)}` : ''
    return api.get<PullOut>(`/sync/pull${qs}`)
  },
}
