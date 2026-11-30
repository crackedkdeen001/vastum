import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  Legend, ResponsiveContainer, PieChart, Pie, Cell, Sector,
} from 'recharts'
import { useState } from 'react'
import { Card } from '@/components/ui/Card'
import { SectionTitle } from '@/components/ui/Typography'
import { DemoFooter } from '@/components/ui/DemoFooter'
import { PHASE_METRICS, TOP_WASTED_ITEMS, MOCK_CHARTS } from '@/pages/dashboard/mock'

// ─── Colour palette ───────────────────────────────────────────────────────────
const WASTE_COLORS = ['#DC2626', '#F97316', '#EAB308', '#3B82F6', '#8B5CF6']

// ─── Formatters ───────────────────────────────────────────────────────────────
function mFmt(v: number)  { return `₦${v.toFixed(1)}M` }
function kFmt(v: number)  { return `₦${(v / 1000).toFixed(0)}K` }
function pctFmt(v: number){ return `${v.toFixed(1)}%` }

// ─── Summary stat cards ───────────────────────────────────────────────────────
function StatCard({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-xl border border-border bg-surface px-5 py-4">
      <p className="text-xs text-text-muted">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-ink">{value}</p>
      {sub && <p className="mt-0.5 text-xs text-text-muted">{sub}</p>}
    </div>
  )
}

// ─── Phase comparison chart ───────────────────────────────────────────────────
function PhaseComparisonChart() {
  return (
    <Card className="flex flex-col gap-4">
      <div>
        <SectionTitle>Pandemic phase comparison</SectionTitle>
        <p className="mt-0.5 text-xs text-text-muted">Monthly average spend & waste value (₦ millions)</p>
      </div>
      <ResponsiveContainer width="100%" height={240}>
        <BarChart data={PHASE_METRICS} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#E1E7E7" vertical={false} />
          <XAxis
            dataKey="phase"
            tick={{ fontSize: 10, fill: '#5F6E70', fontFamily: 'Plus Jakarta Sans' }}
            axisLine={false} tickLine={false}
          />
          <YAxis
            tickFormatter={v => `₦${v}M`}
            tick={{ fontSize: 10, fill: '#5F6E70', fontFamily: 'JetBrains Mono' }}
            axisLine={false} tickLine={false} width={52}
          />
          <Tooltip
            formatter={(val, name) => [mFmt(val as number), name]}
            contentStyle={{ borderRadius: 12, border: '1px solid #E1E7E7', fontSize: 12 }}
          />
          <Legend wrapperStyle={{ fontSize: 12, fontFamily: 'Plus Jakarta Sans', paddingTop: 8 }} />
          <Bar dataKey="spend" name="Total spend"  fill="#3F4D4F" radius={[4, 4, 0, 0]} />
          <Bar dataKey="waste" name="Waste value"  fill="#DC2626" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </Card>
  )
}

// ─── Waste rate by phase ──────────────────────────────────────────────────────
function WasteRateChart() {
  return (
    <Card className="flex flex-col gap-4">
      <div>
        <SectionTitle>Waste rate by phase</SectionTitle>
        <p className="mt-0.5 text-xs text-text-muted">Waste as % of total spend</p>
      </div>
      <ResponsiveContainer width="100%" height={240}>
        <BarChart data={PHASE_METRICS} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#E1E7E7" vertical={false} />
          <XAxis
            dataKey="phase"
            tick={{ fontSize: 10, fill: '#5F6E70', fontFamily: 'Plus Jakarta Sans' }}
            axisLine={false} tickLine={false}
          />
          <YAxis
            tickFormatter={v => `${v}%`}
            tick={{ fontSize: 10, fill: '#5F6E70', fontFamily: 'JetBrains Mono' }}
            axisLine={false} tickLine={false} width={36}
          />
          <Tooltip
            formatter={(val) => [pctFmt(val as number), 'Waste rate']}
            contentStyle={{ borderRadius: 12, border: '1px solid #E1E7E7', fontSize: 12 }}
          />
          <Bar dataKey="wasteRate" name="Waste rate %" fill="#F97316" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </Card>
  )
}

// ─── Top wasted items ─────────────────────────────────────────────────────────
function TopWastedChart() {
  return (
    <Card className="flex flex-col gap-4">
      <div>
        <SectionTitle>Top 8 wasted items</SectionTitle>
        <p className="mt-0.5 text-xs text-text-muted">Cumulative waste value (₦ thousands)</p>
      </div>
      <ResponsiveContainer width="100%" height={240}>
        <BarChart
          layout="vertical"
          data={TOP_WASTED_ITEMS}
          margin={{ top: 4, right: 16, left: 8, bottom: 0 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="#E1E7E7" horizontal={false} />
          <XAxis
            type="number"
            tickFormatter={kFmt}
            tick={{ fontSize: 10, fill: '#5F6E70', fontFamily: 'JetBrains Mono' }}
            axisLine={false} tickLine={false}
          />
          <YAxis
            type="category"
            dataKey="name"
            width={148}
            tick={{ fontSize: 10, fill: '#3F4D4F', fontFamily: 'Plus Jakarta Sans' }}
            axisLine={false} tickLine={false}
          />
          <Tooltip
            formatter={(val) => [kFmt(val as number), 'Waste value']}
            contentStyle={{ borderRadius: 12, border: '1px solid #E1E7E7', fontSize: 12 }}
          />
          <Bar dataKey="waste" fill="#DC2626" radius={[0, 4, 4, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </Card>
  )
}

// ─── Waste by reason (pie) ────────────────────────────────────────────────────
function ActiveShape(props: Parameters<typeof Sector>[0] & { payload?: { name: string }; value?: number }) {
  const { cx = 0, cy = 0, innerRadius = 0, outerRadius = 0, startAngle, endAngle, fill, payload, value } = props
  return (
    <g>
      <text x={cx} y={cy - 8} textAnchor="middle" fill="#3F4D4F" fontSize={13} fontWeight={600}>
        {payload?.name}
      </text>
      <text x={cx} y={cy + 12} textAnchor="middle" fill="#5F6E70" fontSize={11}>
        ₦{((value ?? 0) / 1_000_000).toFixed(1)}M
      </text>
      <Sector cx={cx} cy={cy} innerRadius={innerRadius} outerRadius={(outerRadius as number) + 6}
        startAngle={startAngle} endAngle={endAngle} fill={fill} />
      <Sector cx={cx} cy={cy} innerRadius={(outerRadius as number) + 10} outerRadius={(outerRadius as number) + 14}
        startAngle={startAngle} endAngle={endAngle} fill={fill} />
    </g>
  )
}

function WasteByReasonChart() {
  const [activeIdx, setActiveIdx] = useState(0)

  return (
    <Card className="flex flex-col gap-4">
      <div>
        <SectionTitle>Waste by reason</SectionTitle>
        <p className="mt-0.5 text-xs text-text-muted">Click a segment to highlight</p>
      </div>
      <ResponsiveContainer width="100%" height={240}>
        <PieChart>
          <Pie
            activeIndex={activeIdx}
            activeShape={ActiveShape as Parameters<typeof Pie>[0]['activeShape']}
            data={MOCK_CHARTS.wasteByReason}
            cx="50%" cy="50%"
            innerRadius={60} outerRadius={90}
            dataKey="value"
            onMouseEnter={(_, idx) => setActiveIdx(idx)}
          >
            {MOCK_CHARTS.wasteByReason.map((_, i) => (
              <Cell key={i} fill={WASTE_COLORS[i % WASTE_COLORS.length]} />
            ))}
          </Pie>
        </PieChart>
      </ResponsiveContainer>
    </Card>
  )
}

// ─── Page ─────────────────────────────────────────────────────────────────────
export default function AnalyticsPage() {
  // Totals for summary cards
  const totalSpend = PHASE_METRICS.reduce((s, p) => s + p.spend, 0)
  const totalWaste = PHASE_METRICS.reduce((s, p) => s + p.waste, 0)
  const peakWasteRate = Math.max(...PHASE_METRICS.map(p => p.wasteRate))
  const currentWasteRate = PHASE_METRICS[PHASE_METRICS.length - 1].wasteRate
  const improvement = peakWasteRate - currentWasteRate

  return (
    <div className="mx-auto max-w-content space-y-6 px-6 py-6 md:px-8 md:py-8">
      <SectionTitle>Analytics</SectionTitle>

      {/* Summary cards */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard
          label="Total spend (all phases)"
          value={`₦${totalSpend.toFixed(0)}M`}
          sub="monthly avg"
        />
        <StatCard
          label="Total waste value"
          value={`₦${totalWaste.toFixed(1)}M`}
          sub="monthly avg"
        />
        <StatCard
          label="Peak waste rate"
          value={`${peakWasteRate.toFixed(1)}%`}
          sub="Acute Pandemic phase"
        />
        <StatCard
          label="Improvement vs. peak"
          value={`−${improvement.toFixed(1)}pp`}
          sub="current vs. acute phase"
        />
      </div>

      {/* Charts grid */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <PhaseComparisonChart />
        <WasteRateChart />
        <TopWastedChart />
        <WasteByReasonChart />
      </div>

      <DemoFooter />
    </div>
  )
}
