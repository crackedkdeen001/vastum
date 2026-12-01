import { useQuery } from '@tanstack/react-query'
import { analyticsApi } from '@/api/analytics'
import { SectionTitle } from '@/components/ui/Typography'
import { LoadingSkeleton } from '@/components/ui/ScreenStates'

export default function AnalyticsPage() {
  const { data: config, isLoading } = useQuery({
    queryKey: ['config', 'dashboard'],
    queryFn: () => analyticsApi.dashboardConfig(),
    staleTime: Infinity,
  })

  const src = config?.embed_url ?? null

  return (
    <div className="mx-auto max-w-content space-y-6 px-6 py-6 md:px-8 md:py-8">
      <SectionTitle>Analytics</SectionTitle>

      {isLoading && <LoadingSkeleton />}

      {!isLoading && !src && (
        <p className="py-12 text-center text-sm text-text-muted">
          No analytics dashboard configured.
        </p>
      )}

      {src && (
        <div
          className="overflow-hidden rounded-2xl border border-border shadow-sm"
          style={{ position: 'relative', paddingBottom: '47.5%', height: 0 }}
        >
          <iframe
            title="Vastum Analytics"
            src={src}
            allowFullScreen
            style={{ position: 'absolute', top: 0, left: 0, width: '100%', height: '100%', border: 0 }}
          />
        </div>
      )}

      <p className="text-center text-xs text-text-muted">
        Synthetic data — simulated for the 10Alytics Hackathon; not real-world evidence
      </p>
    </div>
  )
}
