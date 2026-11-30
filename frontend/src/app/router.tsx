import { lazy, Suspense } from 'react'
import { createBrowserRouter, Navigate } from 'react-router-dom'
import { RequireAuth } from '@/components/guards/RequireAuth'
import { RequireRole } from '@/components/guards/RequireRole'
import { AppShell } from '@/components/layout/AppShell'
import { LoadingSkeleton } from '@/components/ui/ScreenStates'

// ─── Lazy auth pages ──────────────────────────────────────────────────────────

const LoginPage        = lazy(() => import('@/pages/auth/LoginPage'))
const RegisterPage     = lazy(() => import('@/pages/auth/RegisterPage'))
const InviteAcceptPage = lazy(() => import('@/pages/auth/InviteAcceptPage'))
const SetupWizard      = lazy(() => import('@/pages/auth/SetupWizard'))

// ─── Lazy app pages ───────────────────────────────────────────────────────────

const DashboardPage      = lazy(() => import('@/pages/dashboard/DashboardPage'))
const AnalyticsPage      = lazy(() => import('@/pages/analytics/AnalyticsPage'))
const StockPage          = lazy(() => import('@/pages/stock/StockPage'))
const HistoryPage        = lazy(() => import('@/pages/history/HistoryPage'))
const LogPage            = lazy(() => import('@/pages/log/LogPage'))
const RecommendationsPage = lazy(() => import('@/pages/recommendations/RecommendationsPage'))
const ImportPage         = lazy(() => import('@/pages/import/ImportPage'))
const SettingsPage       = lazy(() => import('@/pages/settings/SettingsPage'))
const SyncPage           = lazy(() => import('@/pages/sync/SyncPage'))

function PageLoader() {
  return <div className="min-h-dvh bg-bg"><LoadingSkeleton /></div>
}

function S({ children }: { children: React.ReactNode }) {
  return <Suspense fallback={<PageLoader />}>{children}</Suspense>
}

// ─── Router ───────────────────────────────────────────────────────────────────

export const router = createBrowserRouter([
  // ── Public (no shell) ─────────────────────────────────────────────────────
  {
    path: '/login',
    element: <S><LoginPage /></S>,
  },
  {
    path: '/register',
    element: <S><RegisterPage /></S>,
  },
  {
    path: '/invite/accept',
    element: <S><InviteAcceptPage /></S>,
  },

  // ── Admin setup wizard (protected, no shell) ───────────────────────────────
  {
    path: '/setup',
    element: (
      <RequireAuth>
        <RequireRole roles={['admin']}>
          <S><SetupWizard /></S>
        </RequireRole>
      </RequireAuth>
    ),
  },

  // ── App routes (protected, inside AppShell) ────────────────────────────────
  {
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    children: [
      { path: '/dashboard',       element: <S><DashboardPage /></S> },
      { path: '/analytics',       element: <S><AnalyticsPage /></S> },
      { path: '/stock',           element: <S><StockPage /></S> },
      { path: '/history',         element: <S><HistoryPage /></S> },
      {
        path: '/log',
        element: (
          <RequireRole roles={['admin', 'logger']}>
            <S><LogPage /></S>
          </RequireRole>
        ),
      },
      {
        path: '/recommendations',
        element: (
          <RequireRole roles={['admin', 'viewer']}>
            <S><RecommendationsPage /></S>
          </RequireRole>
        ),
      },
      {
        path: '/import',
        element: (
          <RequireRole roles={['admin']}>
            <S><ImportPage /></S>
          </RequireRole>
        ),
      },
      { path: '/settings', element: <S><SettingsPage /></S> },
      { path: '/sync',     element: <S><SyncPage /></S> },
    ],
  },

  // ── Fallbacks ─────────────────────────────────────────────────────────────
  { path: '/', element: <Navigate to="/dashboard" replace /> },
  { path: '*', element: <Navigate to="/dashboard" replace /> },
])
