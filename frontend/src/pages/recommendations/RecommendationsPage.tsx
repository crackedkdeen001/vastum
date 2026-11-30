import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { PackageMinus, Clock } from 'lucide-react'
import { stockApi } from '@/api/stock'
import { useItemMap } from '@/hooks/useItems'
import { Card } from '@/components/ui/Card'
import { SectionTitle } from '@/components/ui/Typography'
import { LoadingSkeleton, ErrorState, EmptyState } from '@/components/ui/ScreenStates'
import { cn } from '@/lib/cn'

function daysUntil(dateStr: string): number {
  return Math.ceil((new Date(dateStr).getTime() - Date.now()) / 86_400_000)
}

export default function RecommendationsPage() {
  const { data: belowData, isLoading: l1, isError: e1, refetch: r1 } = useQuery({
    queryKey: ['stock', { below_reorder: true, limit: 50 }],
    queryFn:  () => stockApi.list({ below_reorder: true, limit: 50 }),
    staleTime: 1000 * 60 * 5,
  })

  const { data: allStock, isLoading: l2, isError: e2, refetch: r2 } = useQuery({
    queryKey: ['stock', { limit: 200 }],
    queryFn:  () => stockApi.list({ limit: 200 }),
    staleTime: 1000 * 60 * 5,
  })

  const itemMap = useItemMap()

  const nearExpiry = useMemo(() => {
    if (!allStock) return []
    return (allStock.items ?? [])
      .filter(r => r.earliest_expiry && daysUntil(r.earliest_expiry) <= 30)
      .sort((a, b) => daysUntil(a.earliest_expiry!) - daysUntil(b.earliest_expiry!))
  }, [allStock])

  if (l1 || l2) return (
    <div className="mx-auto max-w-content px-6 py-6 md:px-8 md:py-8">
      <LoadingSkeleton />
    </div>
  )

  if (e1 || e2) return (
    <div className="mx-auto max-w-content px-6 py-6 md:px-8 md:py-8">
      <ErrorState message="Failed to load recommendations." onRetry={() => { r1(); r2() }} />
    </div>
  )

  return (
    <div className="mx-auto max-w-content space-y-6 px-6 py-6 md:px-8 md:py-8">
      <SectionTitle>Recommendations</SectionTitle>

      {/* Below reorder level */}
      <Card className="space-y-4">
        <div className="flex items-center gap-2">
          <PackageMinus className="h-5 w-5 text-critical" strokeWidth={1.5} />
          <p className="font-medium text-ink">Below reorder level</p>
          {!!(belowData?.items?.length) && (
            <span className="ml-auto rounded-full bg-critical/10 px-2 py-0.5 text-xs font-medium text-critical">
              {belowData.items.length}
            </span>
          )}
        </div>

        {!(belowData?.items?.length) ? (
          <EmptyState heading="All items above reorder levels" icon={<PackageMinus className="h-10 w-10" strokeWidth={1.5} />} />
        ) : (
          <ul className="space-y-2">
            {(belowData?.items ?? []).map(row => {
              const item = itemMap.get(row.item_id)
              return (
                <li key={row.item_id} className="flex items-center justify-between gap-4 rounded-xl border border-border px-4 py-3">
                  <div>
                    <p className="text-sm font-medium text-ink">{item?.name ?? '—'}</p>
                    <p className="text-xs capitalize text-text-muted">{item?.category ?? '—'}</p>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-semibold text-critical">
                      {row.on_hand.toLocaleString()} {item?.base_unit}
                    </p>
                    {item?.reorder_level != null && (
                      <p className="text-xs text-text-muted">
                        Reorder at {item.reorder_level.toLocaleString()}
                      </p>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </Card>

      {/* Near expiry */}
      <Card className="space-y-4">
        <div className="flex items-center gap-2">
          <Clock className="h-5 w-5 text-warning-text" strokeWidth={1.5} />
          <p className="font-medium text-ink">Expiring within 30 days</p>
          {nearExpiry.length > 0 && (
            <span className="ml-auto rounded-full bg-warning/10 px-2 py-0.5 text-xs font-medium text-warning-text">
              {nearExpiry.length}
            </span>
          )}
        </div>

        {nearExpiry.length === 0 ? (
          <EmptyState heading="No items expiring soon" icon={<Clock className="h-10 w-10" strokeWidth={1.5} />} />
        ) : (
          <ul className="space-y-2">
            {nearExpiry.map(row => {
              const item = itemMap.get(row.item_id)
              const days = daysUntil(row.earliest_expiry!)
              return (
                <li key={row.item_id} className="flex items-center justify-between gap-4 rounded-xl border border-border px-4 py-3">
                  <div>
                    <p className="text-sm font-medium text-ink">{item?.name ?? '—'}</p>
                    <p className="text-xs text-text-muted">{row.earliest_expiry}</p>
                  </div>
                  <div className="text-right">
                    <p className={cn(
                      'text-sm font-semibold',
                      days <= 0 ? 'text-critical' : days <= 7 ? 'text-critical' : 'text-warning-text',
                    )}>
                      {days <= 0 ? 'Expired' : `${days}d`}
                    </p>
                    <p className="text-xs text-text-muted">
                      {row.on_hand.toLocaleString()} {item?.base_unit}
                    </p>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </Card>
    </div>
  )
}
