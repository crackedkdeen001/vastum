import {
  LineChart, Line, XAxis, YAxis,
  CartesianGrid, Tooltip, Legend, ResponsiveContainer,
} from 'recharts'
import { Card } from '@/components/ui/Card'
import { SectionTitle } from '@/components/ui/Typography'
import { LoadingSkeleton, ErrorState } from '@/components/ui/ScreenStates'
import { DemoFooter } from '@/components/ui/DemoFooter'
import { useDashboardCharts, type DateRange } from './hooks'

function nairaShort(val: number): string {
  if (val >= 1_000_000) return `₦${(val / 1_000_000).toFixed(0)}M`
  if (val >= 1_000)     return `₦${(val / 1_000).toFixed(0)}K`
  return `₦${val}`
}

function tooltipFmt(val: unknown): [string, string] {
  return [nairaShort(val as number), '']
}

export function SpendWasteTrendChart({ dateRange }: { dateRange: DateRange }) {
  const { data, isLoading, isError, refetch } = useDashboardCharts(dateRange)

  return (
    <Card className="flex flex-col gap-4">
      <SectionTitle>Spend vs waste — 12 months</SectionTitle>

      {isLoading && <LoadingSkeleton />}
      {isError   && <ErrorState message="Failed to load chart." onRetry={refetch} />}

      {data && (
        <ResponsiveContainer width="100%" height={220}>
          <LineChart
            data={data.trend}
            margin={{ top: 4, right: 8, left: 0, bottom: 0 }}
          >
            <CartesianGrid strokeDasharray="3 3" stroke="#E1E7E7" />
            <XAxis
              dataKey="month"
              tick={{ fontSize: 11, fill: '#5F6E70', fontFamily: 'JetBrains Mono' }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              tickFormatter={nairaShort}
              tick={{ fontSize: 11, fill: '#5F6E70', fontFamily: 'JetBrains Mono' }}
              axisLine={false}
              tickLine={false}
              width={48}
            />
            <Tooltip
              formatter={tooltipFmt}
              contentStyle={{ borderRadius: 12, border: '1px solid #E1E7E7', fontSize: 12 }}
            />
            <Legend
              wrapperStyle={{ fontSize: 12, fontFamily: 'Plus Jakarta Sans', paddingTop: 8 }}
            />
            <Line
              type="monotone"
              dataKey="spend"
              name="Total spend"
              stroke="#3F4D4F"
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 4 }}
            />
            <Line
              type="monotone"
              dataKey="waste"
              name="Waste value"
              stroke="#DC2626"
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 4 }}
            />
          </LineChart>
        </ResponsiveContainer>
      )}

      <DemoFooter />
    </Card>
  )
}
