import { create } from 'zustand'

export type SyncStatus = 'synced' | 'syncing' | 'offline' | 'rejected'

interface SyncStore {
  status: SyncStatus
  pendingCount: number
  rejectedCount: number
  lastSyncAt: string | null

  setStatus: (status: SyncStatus) => void
  setPendingCount: (count: number) => void
  setRejectedCount: (count: number) => void
  setLastSyncAt: (iso: string) => void

  // Convenience: update counts and re-derive status in one call
  // Called by the sync engine after each push/pull cycle
  syncComplete: (pending: number, rejected: number, lastSyncAt: string) => void
}

export const useSyncStore = create<SyncStore>((set) => ({
  status: 'synced',
  pendingCount: 0,
  rejectedCount: 0,
  lastSyncAt: null,

  setStatus: (status) => set({ status }),
  setPendingCount: (count) => set({ pendingCount: count }),
  setRejectedCount: (count) => set({ rejectedCount: count }),
  setLastSyncAt: (iso) => set({ lastSyncAt: iso }),

  syncComplete: (pending, rejected, lastSyncAt) =>
    set({
      pendingCount: pending,
      rejectedCount: rejected,
      lastSyncAt,
      status: rejected > 0 ? 'rejected' : pending > 0 ? 'synced' : 'synced',
    }),
}))
