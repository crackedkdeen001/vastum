import { type ReactNode } from 'react'
import { cn } from '@/lib/cn'

// Dark surface — used ONLY on the dashboard KPI vitals strip, nowhere else.

export function MonitorPanel({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn('rounded-card border border-monitor-border bg-monitor-bg p-6', className)}>
      {children}
    </div>
  )
}

export function MonitorLabel({ children, className }: { children: ReactNode; className?: string }) {
  return <p className={cn('micro-label text-monitor-muted', className)}>{children}</p>
}

export function MonitorMetric({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <p
      className={cn(
        'font-grotesk text-[36px] font-normal leading-tight tracking-[-0.03em] text-monitor-text',
        className,
      )}
    >
      {children}
    </p>
  )
}

export function MonitorSecondary({ children, className }: { children: ReactNode; className?: string }) {
  return <p className={cn('text-sm text-monitor-secondary', className)}>{children}</p>
}

export function MonitorLiveDot({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        'inline-block h-2 w-2 rounded-full bg-monitor-accent shadow-monitor-glow',
        className,
      )}
    />
  )
}
