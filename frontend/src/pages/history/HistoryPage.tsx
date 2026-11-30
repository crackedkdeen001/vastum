import { useState } from 'react'
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { History } from 'lucide-react'
import { eventsApi, type EventType, type EventOut } from '@/api/events'
import { useItemMap } from '@/hooks/useItems'
import { useDeptMap } from '@/hooks/useDepartments'
import { useHasRole } from '@/hooks/useRole'
import { Card } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { SectionTitle, MicroLabel } from '@/components/ui/Typography'
import { LoadingSkeleton, ErrorState, EmptyState } from '@/components/ui/ScreenStates'
import { formatDateTime } from '@/lib/date'
import { cn } from '@/lib/cn'

// ─── Event type display metadata ─────────────────────────────────────────────

const TYPE_META: Record<EventType, { label: string; cls: string }> = {
  STOCK_IN:     { label: 'Stock in',    cls: 'bg-good/10 text-good' },
  USAGE:        { label: 'Usage',       cls: 'bg-accent/10 text-accent' },
  WASTE:        { label: 'Waste',       cls: 'bg-critical/10 text-critical' },
  COUNT_ADJUST: { label: 'Count adj.',  cls: 'bg-warning/10 text-warning-text' },
  TRANSFER:     { label: 'Transfer',    cls: 'bg-blue-100 text-blue-700' },
  REVERSAL:     { label: 'Reversal',    cls: 'bg-border text-text-secondary' },
}

function qtyDisplay(e: EventOut): { text: string; cls: string } {
  const q = e.quantity
  const sign = e.delta_sign
  if (sign === 1  || e.type === 'STOCK_IN')           return { text: `+${q.toLocaleString()}`, cls: 'text-good' }
  if (sign === -1 || e.type === 'USAGE' || e.type === 'WASTE') return { text: `-${q.toLocaleString()}`, cls: 'text-critical' }
  return { text: q.toLocaleString(), cls: 'text-text-secondary' }
}

// ─── Reverse modal (inline) ───────────────────────────────────────────────────

function ReverseRow({ event }: { event: EventOut }) {
  const [open, setOpen]   = useState(false)
  const [note, setNote]   = useState('')
  const queryClient       = useQueryClient()

  const { mutate, isPending, isError } = useMutation({
    mutationFn: () => eventsApi.reverse(event.id, note.trim()),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['events'] })
      queryClient.invalidateQueries({ queryKey: ['stock'] })
      setOpen(false)
      setNote('')
    },
  })

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="text-xs text-text-muted underline-offset-2 hover:text-critical hover:underline"
      >
        Reverse
      </button>
    )
  }

  return (
    <div className="flex flex-col gap-2">
      <textarea
        value={note}
        onChange={e => setNote(e.target.value)}
        placeholder="Reason for reversal…"
        rows={2}
        className="w-full rounded-xl border border-border bg-bg px-3 py-2 text-xs text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
      />
      {isError && <p className="text-xs text-critical">Failed to reverse.</p>}
      <div className="flex gap-2">
        <Button size="sm" variant="primary" disabled={!note.trim() || isPending} onClick={() => mutate()}>
          {isPending ? 'Reversing…' : 'Confirm'}
        </Button>
        <Button size="sm" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
      </div>
    </div>
  )
}

// ─── Main page ────────────────────────────────────────────────────────────────

const EVENT_TYPE_OPTIONS: { value: EventType | ''; label: string }[] = [
  { value: '',            label: 'All types' },
  { value: 'STOCK_IN',    label: 'Stock in' },
  { value: 'USAGE',       label: 'Usage' },
  { value: 'WASTE',       label: 'Waste' },
  { value: 'COUNT_ADJUST',label: 'Count adjustment' },
  { value: 'TRANSFER',    label: 'Transfer' },
  { value: 'REVERSAL',    label: 'Reversal' },
]

const SELECT_CLS = 'rounded-xl border border-border bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20'

export default function HistoryPage() {
  const [type, setType]   = useState<EventType | ''>('')
  const [from, setFrom]   = useState('')
  const [to,   setTo]     = useState('')
  const isAdmin           = useHasRole('admin')

  const filters = {
    type: type || undefined,
    from: from || undefined,
    to:   to   || undefined,
  }

  const {
    data, isLoading, isError, refetch,
    fetchNextPage, hasNextPage, isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey:        ['events', filters],
    queryFn:         ({ pageParam }) => eventsApi.list({ ...filters, limit: 50, cursor: pageParam }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: lastPage => lastPage.next_cursor ?? undefined,
  })

  const itemMap = useItemMap()
  const deptMap = useDeptMap()
  const events  = data?.pages?.flatMap(p => p.items ?? []) ?? []

  return (
    <div className="mx-auto max-w-content space-y-6 px-6 py-6 md:px-8 md:py-8">
      <SectionTitle>History</SectionTitle>

      {/* Filters */}
      <div className="flex flex-wrap gap-3">
        <select value={type} onChange={e => setType(e.target.value as EventType | '')} className={SELECT_CLS}>
          {EVENT_TYPE_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <input type="date" value={from} onChange={e => setFrom(e.target.value)} className={SELECT_CLS} placeholder="From" />
        <input type="date" value={to}   onChange={e => setTo(e.target.value)}   className={SELECT_CLS} placeholder="To" />
        {(type || from || to) && (
          <Button variant="ghost" size="sm" onClick={() => { setType(''); setFrom(''); setTo('') }}>
            Clear
          </Button>
        )}
      </div>

      {isLoading && <LoadingSkeleton />}
      {isError   && <ErrorState message="Failed to load history." onRetry={refetch} />}

      {!isLoading && !isError && events.length === 0 && (
        <EmptyState
          icon={<History className="h-10 w-10" strokeWidth={1.5} />}
          heading="No events found"
          description="Stock events will appear here after they are logged."
        />
      )}

      {events.length > 0 && (
        <Card className="overflow-hidden p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-surface/50">
                  <th className="px-4 py-3 text-left text-xs font-medium text-text-muted">Type</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-text-muted">Item</th>
                  <th className="px-4 py-3 text-right text-xs font-medium text-text-muted">Qty</th>
                  <th className="hidden px-4 py-3 text-left text-xs font-medium text-text-muted sm:table-cell">Department</th>
                  <th className="hidden px-4 py-3 text-left text-xs font-medium text-text-muted md:table-cell">Date</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-text-muted">Status</th>
                  {isAdmin && <th className="px-4 py-3" />}
                </tr>
              </thead>
              <tbody>
                {events.map(ev => {
                  const item     = itemMap.get(ev.item_id)
                  const dept     = ev.department_id ? deptMap.get(ev.department_id) : null
                  const meta     = TYPE_META[ev.type]
                  const qty      = qtyDisplay(ev)
                  const canRev   = isAdmin && ev.status === 'ACCEPTED' && ev.type !== 'REVERSAL'
                  return (
                    <tr key={ev.id} className="border-b border-divider-subtle last:border-0 hover:bg-surface/50 transition-colors">
                      <td className="px-4 py-3">
                        <span className={cn('rounded-lg px-2 py-0.5 text-xs font-medium', meta.cls)}>
                          {meta.label}
                        </span>
                      </td>
                      <td className="px-4 py-3 font-medium text-ink">
                        {item?.name ?? <span className="font-mono text-xs text-text-muted">{ev.item_id.slice(0,8)}</span>}
                      </td>
                      <td className={cn('px-4 py-3 text-right font-mono text-sm font-semibold', qty.cls)}>
                        {qty.text}
                        {item?.base_unit && <span className="ml-1 text-xs font-normal text-text-muted">{item.base_unit}</span>}
                      </td>
                      <td className="hidden px-4 py-3 text-text-secondary sm:table-cell">
                        {dept?.name ?? '—'}
                      </td>
                      <td className="hidden px-4 py-3 md:table-cell">
                        <MicroLabel className="text-text-muted">{formatDateTime(ev.occurred_at)}</MicroLabel>
                      </td>
                      <td className="px-4 py-3">
                        <span className={cn(
                          'rounded-lg px-2 py-0.5 text-xs font-medium',
                          ev.status === 'ACCEPTED' ? 'bg-good/10 text-good' : 'bg-critical/10 text-critical',
                        )}>
                          {ev.status === 'ACCEPTED' ? 'OK' : 'Rejected'}
                        </span>
                        {ev.reject_reason && (
                          <p className="mt-0.5 text-[10px] text-critical">{ev.reject_reason}</p>
                        )}
                      </td>
                      {isAdmin && (
                        <td className="px-4 py-3">
                          {canRev && <ReverseRow event={ev} />}
                        </td>
                      )}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          {hasNextPage && (
            <div className="border-t border-divider-subtle px-4 py-3 text-center">
              <Button
                variant="ghost"
                size="sm"
                disabled={isFetchingNextPage}
                onClick={() => fetchNextPage()}
              >
                {isFetchingNextPage ? 'Loading…' : 'Load more'}
              </Button>
            </div>
          )}
        </Card>
      )}
    </div>
  )
}
