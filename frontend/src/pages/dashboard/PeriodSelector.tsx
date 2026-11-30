import { cn } from '@/lib/cn'
import { PHASES, type PhaseId } from './mock'

export type Period = '1m' | '3m' | '12m'

const PERIODS: { id: Period; label: string }[] = [
  { id: '1m',  label: 'This month' },
  { id: '3m',  label: 'Last 3 months' },
  { id: '12m', label: 'Last 12 months' },
]

interface Props {
  period: Period
  phase: PhaseId | null
  onPeriod: (p: Period) => void
  onPhase: (p: PhaseId | null) => void
}

export function PeriodSelector({ period, phase, onPeriod, onPhase }: Props) {
  return (
    <div className="flex flex-col gap-2">
      {/* Period segmented control */}
      <div className="flex rounded-xl border border-border bg-surface p-0.5">
        {PERIODS.map(({ id, label }) => (
          <button
            key={id}
            onClick={() => { onPeriod(id); onPhase(null) }}
            aria-pressed={!phase && period === id}
            className={cn(
              'flex-1 rounded-[10px] px-3 py-1.5 text-xs font-medium transition-colors',
              !phase && period === id
                ? 'bg-accent text-white'
                : 'text-text-muted hover:text-ink'
            )}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Pandemic phase chips */}
      <div className="flex flex-wrap gap-1.5">
        {PHASES.map(p => (
          <button
            key={p.id}
            onClick={() => onPhase(phase === p.id ? null : p.id)}
            aria-pressed={phase === p.id}
            className={cn(
              'rounded-chip px-2.5 py-1 text-[11px] font-medium transition-colors border',
              phase === p.id
                ? 'border-accent bg-accent/10 text-accent'
                : 'border-border bg-surface text-text-muted hover:border-accent/40 hover:text-ink'
            )}
          >
            {p.label}
          </button>
        ))}
      </div>
    </div>
  )
}
