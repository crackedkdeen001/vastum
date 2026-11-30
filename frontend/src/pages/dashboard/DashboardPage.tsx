import { useState } from 'react'
import { SectionTitle } from '@/components/ui/Typography'
import { PeriodSelector, type Period } from './PeriodSelector'
import { KpiStrip } from './KpiStrip'
import { WasteBreakdownChart } from './WasteBreakdownChart'
import { SpendWasteTrendChart } from './SpendWasteTrendChart'
import { PHASES, type PhaseId } from './mock'
import type { DateRange } from './hooks'

function getPeriodRange(period: Period): DateRange {
  const to = new Date()
  const from = new Date()
  if (period === '1m')       from.setMonth(from.getMonth() - 1)
  else if (period === '3m')  from.setMonth(from.getMonth() - 3)
  else                       from.setFullYear(from.getFullYear() - 1)
  return {
    from: from.toISOString().split('T')[0],
    to:   to.toISOString().split('T')[0],
  }
}

export default function DashboardPage() {
  const [period, setPeriod] = useState<Period>('3m')
  const [phase, setPhase]   = useState<PhaseId | null>(null)

  const dateRange: DateRange = phase
    ? { from: PHASES.find(p => p.id === phase)!.from, to: PHASES.find(p => p.id === phase)!.to }
    : getPeriodRange(period)

  return (
    <div className="mx-auto max-w-content space-y-6 px-6 py-6 md:px-8 md:py-8">

      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <SectionTitle>Dashboard</SectionTitle>
        <PeriodSelector
          period={period}
          phase={phase}
          onPeriod={(p) => { setPeriod(p); setPhase(null) }}
          onPhase={setPhase}
        />
      </div>

      {/* KPI vitals strip */}
      <KpiStrip dateRange={dateRange} />

      {/* Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <WasteBreakdownChart dateRange={dateRange} />
        <SpendWasteTrendChart dateRange={dateRange} />
      </div>

      {/* Top 5 recommendations preview — added in T-DSH-05 after T-REC-01 */}
    </div>
  )
}
