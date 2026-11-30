import { useState } from 'react'
import {
  BarChart, Bar, Cell, XAxis, YAxis,
  CartesianGrid, Tooltip, ResponsiveContainer,
} from 'recharts'
import { Card } from '@/components/ui/Card'
import { SectionTitle } from '@/components/ui/Typography'
import { LoadingSkeleton, ErrorState } from '@/components/ui/ScreenStates'
import { DemoFooter } from '@/components/ui/DemoFooter'
import { cn } from '@/lib/cn'
import { useDashboardCharts, type DateRange } from './hooks'

// heatmap-1 → heatmap-6 (highest waste = darkest)
const HEATMAP = ['#0F766E', '#5FA7A0', '#8CC0BA', '#B5D6D2', '#D7E9E7', '#EEF5F4']

type Toggle = 'reason' | 'category' | 'dept'

const TOGGLES: { id: Toggle; label: string }[] = [
  { id: 'reason',   label: 'By reason' },
  { id: 'category', label: 'By category' },
  { id: 'dept',     label: 'By department' },
]

function nairaShort(val: number): string {
  if (val >= 1_000_000) return `₦${(val / 1_000_000).toFixed(0)}M`
  if (val >= 1_000)     return `₦${(val / 1_000).toFixed(0)}K`
  return `₦${val}`
}

function tooltipFmt(val: unknown): [string, string] {
  return [nairaShort(val as number), 'Waste value']
}

export function WasteBreakdownChart({ dateRange }: { dateRange: DateRange }) {
  const [toggle, setToggle] = useState<Toggle>('reason')
  const { data, isLoading, isError, refetch } = useDashboardCharts(dateRange)

  const chartData = data
    ? toggle === 'reason'   ? data.wasteByReason
    : toggle === 'category' ? data.wasteByCategory
    :                         data.wasteByDept
    : []

  return (
    <Card className="flex flex-col gap-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <SectionTitle>Waste breakdown</SectionTitle>

        {/* Toggle buttons */}
        <div className="flex rounded-xl border border-border bg-bg p-0.5">
          {TOGGLES.map(({ id, label }) => (
            <button
              key={id}
              onClick={() => setToggle(id)}
              aria-pressed={toggle === id}
              className={cn(
                'rounded-[10px] px-2.5 py-1 text-xs font-medium transition-colors',
                toggle === id
                  ? 'bg-surface text-ink shadow-sm'
                  : 'text-text-muted hover:text-ink'
              )}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {isLoading && <LoadingSkeleton />}
      {isError   && <ErrorState message="Failed to load chart." onRetry={refetch} />}

      {data && (
        <ResponsiveContainer width="100%" height={220}>
          <BarChart
            data={chartData}
            layout="vertical"
            margin={{ top: 0, right: 8, left: 0, bottom: 0 }}
          >
            <CartesianGrid horizontal={false} stroke="#E1E7E7" />
            <XAxis
              type="number"
              tickFormatter={nairaShort}
              tick={{ fontSize: 11, fill: '#5F6E70', fontFamily: 'JetBrains Mono' }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={110}
              tick={{ fontSize: 12, fill: '#3F4D4F', fontFamily: 'Plus Jakarta Sans' }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              formatter={tooltipFmt}
              contentStyle={{ borderRadius: 12, border: '1px solid #E1E7E7', fontSize: 12 }}
              cursor={{ fill: '#0F766E0A' }}
            />
            <Bar dataKey="value" radius={[0, 6, 6, 0]} maxBarSize={28}>
              {chartData.map((_, i) => (
                <Cell key={i} fill={HEATMAP[Math.min(i, HEATMAP.length - 1)]} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      )}

      <DemoFooter />
    </Card>
  )
}
