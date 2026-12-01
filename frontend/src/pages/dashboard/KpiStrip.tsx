import {
  MonitorPanel,
  MonitorLabel,
  MonitorMetric,
  MonitorSecondary,
  MonitorLiveDot,
} from '@/components/ui/MonitorPanel'
import { Card } from '@/components/ui/Card'
import { MetricValue, MicroLabel } from '@/components/ui/Typography'
import { LoadingSkeleton, ErrorState } from '@/components/ui/ScreenStates'
import { formatKobo } from '@/lib/money'
import { cn } from '@/lib/cn'
import { useDashboardKpis, type DateRange } from './hooks'
import type { KpiMetric } from './mock'

// ─── Helpers ──────────────────────────────────────────────────────────────────

function fmtValue(m: KpiMetric): string {
  if (m.unit === 'kobo')    return formatKobo(m.value)
  if (m.unit === 'percent') return `${m.value.toFixed(1)}%`
  return m.value.toString()
}

function changeLabel(m: KpiMetric) {
  if (m.changePct === 0) return { text: '— vs last period', isGood: true }
  const isGood = m.betterWhenDown ? m.changePct < 0 : m.changePct > 0
  const arrow = m.changePct > 0 ? '▲' : '▼'
  const pct   = `${Math.abs(m.changePct * 100).toFixed(0)}%`
  return { text: `${arrow} ${pct} vs last period`, isGood }
}

// ─── Monitor card (dark strip) ────────────────────────────────────────────────

function MonitorKpi({ label, metric, live }: { label: string; metric: KpiMetric; live?: boolean }) {
  const { text, isGood } = changeLabel(metric)
  return (
    <MonitorPanel className="flex-1">
      <div className="flex items-center gap-2">
        <MonitorLabel>{label}</MonitorLabel>
        {live && <MonitorLiveDot />}
      </div>
      <MonitorMetric className="mt-1">{fmtValue(metric)}</MonitorMetric>
      <MonitorSecondary
        className={cn('mt-1 text-xs', isGood ? 'text-good-dark' : 'text-critical-dark')}
      >
        {text}
      </MonitorSecondary>
    </MonitorPanel>
  )
}

// ─── Standard KPI card (light) ───────────────────────────────────────────────

function KpiCard({ label, metric }: { label: string; metric: KpiMetric }) {
  const { text, isGood } = changeLabel(metric)
  return (
    <Card className="flex flex-col gap-1">
      <MicroLabel className="text-text-muted">{label}</MicroLabel>
      <MetricValue size="default" className="mt-0.5 block">{fmtValue(metric)}</MetricValue>
      <p className={cn('text-xs', isGood ? 'text-good' : 'text-critical')}>{text}</p>
    </Card>
  )
}

// ─── Strip ────────────────────────────────────────────────────────────────────

export function KpiStrip({ dateRange }: { dateRange: DateRange }) {
  const { data, isLoading, isError, refetch } = useDashboardKpis(dateRange)

  if (isLoading) return <LoadingSkeleton />
  if (isError || !data) return <ErrorState message="Failed to load KPIs." onRetry={refetch} />

  return (
    <div className="space-y-4">
      {/* Monitor vitals — dark surface */}
      <div className="flex flex-col gap-4 sm:flex-row">
        <MonitorKpi label="Waste value · M1"    metric={data.wasteValue}      live />
        <MonitorKpi label="Waste rate · M2"     metric={data.wasteRate}            />
        <MonitorKpi label="Stockout events · M4" metric={data.stockoutEvents}      />
      </div>

      {/* Standard KPI cards */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiCard label="Total spend"         metric={data.totalSpend}        />
        <KpiCard label="Expiry loss · M3"    metric={data.expiryLoss}        />
        <KpiCard label="Items near expiry"   metric={data.itemsNearExpiry}   />
        <KpiCard label="Below reorder level" metric={data.itemsBelowReorder} />
      </div>
    </div>
  )
}
