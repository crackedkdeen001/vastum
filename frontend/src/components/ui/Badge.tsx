import { type ReactNode } from 'react'
import { cn } from '@/lib/cn'

export type BadgeVariant = 'ok' | 'low' | 'out' | 'expiring' | 'pending' | 'synced' | 'rejected' | 'neutral'

const variantClasses: Record<BadgeVariant, string> = {
  ok:       'bg-good/10       text-good          border-good/20',
  low:      'bg-warning/10    text-warning-text   border-warning/20',
  out:      'bg-critical/10   text-critical-text  border-critical/20',
  expiring: 'bg-warning/10    text-warning-text   border-warning/20',
  pending:  'bg-ink/5         text-text-muted     border-ink/10',
  synced:   'bg-good/10       text-good          border-good/20',
  rejected: 'bg-critical/10   text-critical-text  border-critical/20',
  neutral:  'bg-bg            text-text-muted     border-border',
}

export interface BadgeProps {
  variant?: BadgeVariant
  children: ReactNode
  className?: string
}

export function Badge({ variant = 'neutral', children, className }: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-chip border px-3 py-1 text-xs font-medium leading-tight',
        variantClasses[variant],
        className,
      )}
    >
      {children}
    </span>
  )
}
