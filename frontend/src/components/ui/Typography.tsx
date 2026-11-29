import { type ReactNode } from 'react'
import { cn } from '@/lib/cn'

// ─── MetricValue ──────────────────────────────────────────────────────────────
// Space Grotesk, tabular-nums. Used for ALL metric figures.

type MetricSize = 'hero' | 'monitor' | 'default'

const metricSizes: Record<MetricSize, string> = {
  hero:    'text-[76px] font-light  leading-[0.95] tracking-[-0.045em]',
  monitor: 'text-[36px] font-normal leading-tight  tracking-[-0.03em]',
  default: 'text-2xl    font-normal leading-tight  tracking-[-0.02em]',
}

export interface MetricValueProps {
  size?: MetricSize
  children: ReactNode
  className?: string
  muted?: boolean
}

export function MetricValue({ size = 'default', children, className, muted = false }: MetricValueProps) {
  return (
    <span
      className={cn(
        'font-grotesk',
        metricSizes[size],
        muted ? 'text-text-muted' : 'text-ink',
        className,
      )}
    >
      {children}
    </span>
  )
}

// ─── SectionTitle ─────────────────────────────────────────────────────────────
// Plus Jakarta Sans 600, 17–18 px

export function SectionTitle({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <h2 className={cn('font-jakarta text-[17px] font-semibold leading-snug text-ink', className)}>
      {children}
    </h2>
  )
}

// ─── MicroLabel ───────────────────────────────────────────────────────────────
// JetBrains Mono, 11 px, uppercase, 0.06 em tracking — via CSS .micro-label class

export function MicroLabel({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn('micro-label text-text-muted', className)}>{children}</span>
}
