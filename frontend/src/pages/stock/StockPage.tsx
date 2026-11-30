import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Package2 } from 'lucide-react'
import { stockApi, type StockListParams } from '@/api/stock'
import { ITEM_CATEGORIES, type ItemCategory } from '@/api/items'
import { useItemMap } from '@/hooks/useItems'
import { Card } from '@/components/ui/Card'
import { SectionTitle } from '@/components/ui/Typography'
import { LoadingSkeleton, ErrorState, EmptyState } from '@/components/ui/ScreenStates'
import { formatKobo } from '@/lib/money'
import { cn } from '@/lib/cn'

type CategoryFilter = ItemCategory | 'all'

const CAT_TABS: { id: CategoryFilter; label: string }[] = [
  { id: 'all', label: 'All' },
  ...ITEM_CATEGORIES.map(c => ({ id: c.value as CategoryFilter, label: c.label })),
]

export default function StockPage() {
  const [category, setCategory] = useState<CategoryFilter>('all')
  const [belowReorder, setBelowReorder] = useState(false)

  const params: StockListParams = {
    category:      category === 'all' ? undefined : category,
    below_reorder: belowReorder || undefined,
    limit:         200,
  }

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['stock', params],
    queryFn:  () => stockApi.list(params),
    staleTime: 1000 * 60 * 2,
  })

  const itemMap = useItemMap()

  return (
    <div className="mx-auto max-w-content space-y-6 px-6 py-6 md:px-8 md:py-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <SectionTitle>Stock</SectionTitle>
        <label className="flex cursor-pointer items-center gap-2 text-sm text-text-secondary">
          <input
            type="checkbox"
            checked={belowReorder}
            onChange={e => setBelowReorder(e.target.checked)}
            className="h-4 w-4 rounded accent-critical"
          />
          Below reorder level only
        </label>
      </div>

      {/* Category tabs */}
      <div className="flex gap-1 overflow-x-auto rounded-xl border border-border bg-bg p-0.5">
        {CAT_TABS.map(tab => (
          <button
            key={tab.id}
            onClick={() => setCategory(tab.id)}
            className={cn(
              'whitespace-nowrap rounded-[10px] px-3 py-1.5 text-xs font-medium transition-colors',
              category === tab.id
                ? 'bg-surface text-ink shadow-sm'
                : 'text-text-muted hover:text-ink',
            )}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {isLoading && <LoadingSkeleton />}
      {isError   && <ErrorState message="Failed to load stock." onRetry={refetch} />}

      {data && (data.items?.length ?? 0) === 0 && (
        <EmptyState
          icon={<Package2 className="h-10 w-10" strokeWidth={1.5} />}
          heading="No stock found"
          description="Add items in Settings or use Import to upload your inventory."
        />
      )}

      {data && (data.items?.length ?? 0) > 0 && (
        <Card className="overflow-hidden p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-surface/50">
                  <th className="px-4 py-3 text-left text-xs font-medium text-text-muted">Item</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-text-muted">Category</th>
                  <th className="px-4 py-3 text-right text-xs font-medium text-text-muted">On hand</th>
                  <th className="hidden px-4 py-3 text-right text-xs font-medium text-text-muted sm:table-cell">Value</th>
                  <th className="hidden px-4 py-3 text-right text-xs font-medium text-text-muted md:table-cell">Earliest expiry</th>
                </tr>
              </thead>
              <tbody>
                {(data.items ?? []).map(row => {
                  const item = itemMap.get(row.item_id)
                  const isBelowReorder = !!item?.reorder_level && row.on_hand <= item.reorder_level
                  return (
                    <tr
                      key={row.item_id}
                      className="border-b border-divider-subtle last:border-0 transition-colors hover:bg-surface/50"
                    >
                      <td className="px-4 py-3">
                        <span className={cn('font-medium', isBelowReorder ? 'text-critical' : 'text-ink')}>
                          {item?.name ?? <span className="font-mono text-text-muted">{row.item_id.slice(0, 8)}…</span>}
                        </span>
                      </td>
                      <td className="px-4 py-3 capitalize text-text-secondary">
                        {item?.category ?? '—'}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <span className={cn('font-mono text-sm', isBelowReorder ? 'font-semibold text-critical' : 'text-ink')}>
                          {row.on_hand.toLocaleString()}
                        </span>
                        {item?.base_unit && (
                          <span className="ml-1 text-xs text-text-muted">{item.base_unit}</span>
                        )}
                        {isBelowReorder && (
                          <span className="ml-2 rounded-full bg-critical/10 px-1.5 py-0.5 text-[10px] font-medium text-critical">
                            low
                          </span>
                        )}
                      </td>
                      <td className="hidden px-4 py-3 text-right font-mono text-sm text-text-secondary sm:table-cell">
                        {formatKobo(row.value_kobo)}
                      </td>
                      <td className="hidden px-4 py-3 text-right text-xs text-text-muted md:table-cell">
                        {row.earliest_expiry ?? '—'}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}
