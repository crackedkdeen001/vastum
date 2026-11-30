import { useState } from 'react'
import { RefreshCw, Wifi, WifiOff, CheckCircle2 } from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { syncApi } from '@/api/sync'
import { useSyncStore } from '@/stores/syncStore'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { SectionTitle, MicroLabel } from '@/components/ui/Typography'
import { formatDateTime } from '@/lib/date'

export default function SyncPage() {
  const [isSyncing, setIsSyncing] = useState(false)
  const [syncError, setSyncError]   = useState<string | null>(null)
  const [syncDone, setSyncDone]     = useState(false)

  const { lastSyncAt, setLastSyncAt, setStatus } = useSyncStore()
  const queryClient = useQueryClient()
  const isOnline = navigator.onLine

  const handleSync = async () => {
    setIsSyncing(true)
    setSyncError(null)
    setSyncDone(false)
    setStatus('syncing')
    try {
      await syncApi.pull(lastSyncAt ?? undefined)
      const now = new Date().toISOString()
      setLastSyncAt(now)
      setStatus('synced')
      setSyncDone(true)
      queryClient.invalidateQueries({ queryKey: ['stock'] })
      queryClient.invalidateQueries({ queryKey: ['events'] })
      queryClient.invalidateQueries({ queryKey: ['items'] })
      queryClient.invalidateQueries({ queryKey: ['departments'] })
      queryClient.invalidateQueries({ queryKey: ['suppliers'] })
      queryClient.invalidateQueries({ queryKey: ['alerts', 'unread'] })
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Sync failed'
      setSyncError(msg)
      setStatus('offline')
    } finally {
      setIsSyncing(false)
    }
  }

  return (
    <div className="mx-auto max-w-content space-y-6 px-6 py-6 md:px-8 md:py-8">
      <SectionTitle>Sync</SectionTitle>

      <Card className="space-y-4">
        {/* Status row */}
        <div className="flex items-center gap-3">
          {isOnline
            ? <Wifi className="h-5 w-5 shrink-0 text-good" strokeWidth={1.5} />
            : <WifiOff className="h-5 w-5 shrink-0 text-critical" strokeWidth={1.5} />}
          <div>
            <p className="text-sm font-medium text-ink">{isOnline ? 'Online' : 'Offline'}</p>
            <MicroLabel className="text-text-muted">
              {lastSyncAt ? `Last synced: ${formatDateTime(lastSyncAt)}` : 'Never synced'}
            </MicroLabel>
          </div>
        </div>

        {syncError && (
          <p className="rounded-xl bg-critical/5 px-4 py-2 text-sm text-critical">{syncError}</p>
        )}

        {syncDone && !syncError && (
          <div className="flex items-center gap-2 rounded-xl bg-good/5 px-4 py-2">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-good" strokeWidth={1.5} />
            <p className="text-sm text-good">Sync complete — all queries refreshed.</p>
          </div>
        )}

        <Button
          variant="primary"
          size="md"
          onClick={handleSync}
          disabled={!isOnline || isSyncing}
        >
          <RefreshCw
            className={`mr-2 h-4 w-4 ${isSyncing ? 'animate-spin' : ''}`}
            strokeWidth={1.5}
          />
          {isSyncing ? 'Syncing…' : 'Sync now'}
        </Button>
      </Card>

      <Card className="space-y-2">
        <p className="text-sm font-medium text-ink">Offline queue</p>
        <p className="text-sm text-text-muted">
          Automatic offline event queuing is coming in a future release.
          All stock log actions currently require an internet connection.
        </p>
      </Card>
    </div>
  )
}
