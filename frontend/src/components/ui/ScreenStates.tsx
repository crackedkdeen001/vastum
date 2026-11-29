import { type ReactNode } from 'react'
import { AlertCircle, Inbox, WifiOff } from 'lucide-react'
import { cn } from '@/lib/cn'
import { Button } from './Button'
import { formatDateTime } from '@/lib/date'

// ─── Skeleton ─────────────────────────────────────────────────────────────────

function SkeletonLine({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded-lg bg-border', className)} />
}

export function LoadingSkeleton({ className }: { className?: string }) {
  return (
    <div className={cn('space-y-3 p-6', className)}>
      <SkeletonLine className="h-4 w-3/4" />
      <SkeletonLine className="h-4 w-1/2" />
      <SkeletonLine className="h-4 w-5/6" />
      <SkeletonLine className="h-4 w-2/3" />
    </div>
  )
}

// ─── Empty state ──────────────────────────────────────────────────────────────

export interface EmptyStateProps {
  icon?: ReactNode
  heading: string
  description?: string
  action?: ReactNode
  className?: string
}

export function EmptyState({ icon, heading, description, action, className }: EmptyStateProps) {
  return (
    <div className={cn('flex flex-col items-center justify-center gap-3 py-16 text-center', className)}>
      <div className="text-border">
        {icon ?? <Inbox className="h-10 w-10" strokeWidth={1.5} />}
      </div>
      <div className="space-y-1">
        <p className="text-sm font-medium text-ink">{heading}</p>
        {description && <p className="text-sm text-text-muted">{description}</p>}
      </div>
      {action}
    </div>
  )
}

// ─── Error state ──────────────────────────────────────────────────────────────

export interface ErrorStateProps {
  message?: string
  onRetry?: () => void
  className?: string
}

export function ErrorState({
  message = 'Something went wrong.',
  onRetry,
  className,
}: ErrorStateProps) {
  return (
    <div className={cn('flex flex-col items-center justify-center gap-3 py-16 text-center', className)}>
      <AlertCircle className="h-10 w-10 text-critical" strokeWidth={1.5} />
      <p className="text-sm text-text-secondary">{message}</p>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  )
}

// ─── Offline state ────────────────────────────────────────────────────────────

export interface OfflineStateProps {
  lastSyncAt?: string | null
  className?: string
}

export function OfflineState({ lastSyncAt, className }: OfflineStateProps) {
  return (
    <div
      className={cn(
        'flex items-center gap-3 rounded-xl border border-warning/30 bg-warning/5 px-4 py-3',
        className,
      )}
    >
      <WifiOff className="h-4 w-4 shrink-0 text-warning-text" strokeWidth={1.5} />
      <div>
        <p className="text-sm font-medium text-warning-text">You&apos;re offline</p>
        {lastSyncAt ? (
          <p className="micro-label mt-0.5 text-text-muted">
            Last synced: {formatDateTime(lastSyncAt)}
          </p>
        ) : (
          <p className="micro-label mt-0.5 text-text-muted">Showing cached data</p>
        )}
      </div>
    </div>
  )
}
