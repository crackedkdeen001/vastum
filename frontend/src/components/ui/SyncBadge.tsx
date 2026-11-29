import { Loader2 } from 'lucide-react'
import { cn } from '@/lib/cn'
import { useSyncStore, type SyncStatus } from '@/stores/syncStore'

// ─── Pure display component (used in showcase and tests) ──────────────────────

export interface SyncBadgeProps {
  status: SyncStatus
  pendingCount?: number
  rejectedCount?: number
  onRejectedClick?: () => void
  className?: string
}

function StatusDot({ color }: { color: 'good' | 'warning' | 'critical' }) {
  const colorClass = {
    good:     'bg-good     shadow-ring-good',
    warning:  'bg-warning   shadow-ring-warning',
    critical: 'bg-critical  shadow-ring-critical',
  }[color]
  return <span className={cn('inline-block h-2 w-2 rounded-full', colorClass)} />
}

export function SyncBadge({
  status,
  pendingCount = 0,
  rejectedCount = 0,
  onRejectedClick,
  className,
}: SyncBadgeProps) {
  const base = 'inline-flex items-center gap-1.5 select-none'

  if (status === 'syncing') {
    return (
      <div className={cn(base, className)}>
        <Loader2 className="h-3 w-3 animate-spin text-accent" strokeWidth={2} />
        <span className="micro-label text-text-muted">Syncing</span>
      </div>
    )
  }

  if (status === 'offline') {
    return (
      <div className={cn(base, className)}>
        <StatusDot color="warning" />
        <span className="micro-label text-warning-text">
          Offline{pendingCount > 0 ? ` · ${pendingCount} pending` : ''}
        </span>
      </div>
    )
  }

  if (status === 'rejected') {
    return (
      <button
        onClick={onRejectedClick}
        className={cn(base, 'cursor-pointer hover:opacity-80 transition-opacity', className)}
      >
        <StatusDot color="critical" />
        <span className="micro-label text-critical-text">{rejectedCount} rejected</span>
      </button>
    )
  }

  // synced (default)
  return (
    <div className={cn(base, className)}>
      <StatusDot color="good" />
      <span className="micro-label text-good">Synced</span>
    </div>
  )
}

// ─── Store-connected version (used in AppShell) ───────────────────────────────

export function AppSyncBadge({
  onRejectedClick,
  className,
}: {
  onRejectedClick?: () => void
  className?: string
}) {
  const { status, pendingCount, rejectedCount } = useSyncStore()
  return (
    <SyncBadge
      status={status}
      pendingCount={pendingCount}
      rejectedCount={rejectedCount}
      onRejectedClick={onRejectedClick}
      className={className}
    />
  )
}
