export function DemoFooter() {
  if (import.meta.env.VITE_DEMO_MODE !== 'true') return null

  return (
    <div className="mt-6 border-t border-divider-subtle py-3 text-center">
      <p className="micro-label text-text-muted">
        Synthetic data — simulated for the 10Alytics Hackathon; not real-world evidence
      </p>
    </div>
  )
}
