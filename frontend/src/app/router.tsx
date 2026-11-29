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

function PageLoader() {
  return <div className="min-h-dvh bg-bg"><LoadingSkeleton /></div>
}

// ─── Placeholder shells (replaced by their own epics) ────────────────────────

function PlaceholderPage({ title }: { title: string }) {
  return (
    <div className="px-6 py-10">
      <p className="text-sm text-text-muted">{title} — coming soon</p>
    </div>
  )
}

// ─── Router ───────────────────────────────────────────────────────────────────

export const router = createBrowserRouter([
  // ── Public (no shell) ─────────────────────────────────────────────────────
  {
    path: '/login',
    element: <Suspense fallback={<PageLoader />}><LoginPage /></Suspense>,
  },
  {
    path: '/register',
    element: <Suspense fallback={<PageLoader />}><RegisterPage /></Suspense>,
  },
  {
    path: '/invite/accept',
    element: <Suspense fallback={<PageLoader />}><InviteAcceptPage /></Suspense>,
  },

  // ── Admin setup wizard (protected, no shell) ───────────────────────────────
  {
    path: '/setup',
    element: (
      <RequireAuth>
        <RequireRole roles={['admin']}>
          <Suspense fallback={<PageLoader />}><SetupWizard /></Suspense>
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
      { path: '/dashboard',       element: <PlaceholderPage title="Dashboard" /> },
      {
        path: '/log',
        element: (
          <RequireRole roles={['admin', 'logger']}>
            <PlaceholderPage title="Stock log" />
          </RequireRole>
        ),
      },
      { path: '/stock',    element: <PlaceholderPage title="Stock" /> },
      { path: '/history',  element: <PlaceholderPage title="History" /> },
      {
        path: '/recommendations',
        element: (
          <RequireRole roles={['admin', 'viewer']}>
            <PlaceholderPage title="Recommendations" />
          </RequireRole>
        ),
      },
      {
        path: '/analytics',
        element: (
          <RequireRole roles={['admin', 'viewer']}>
            <PlaceholderPage title="Analytics" />
          </RequireRole>
        ),
      },
      {
        path: '/import',
        element: (
          <RequireRole roles={['admin']}>
            <PlaceholderPage title="Import" />
          </RequireRole>
        ),
      },
      { path: '/settings', element: <PlaceholderPage title="Settings" /> },
      { path: '/sync',     element: <PlaceholderPage title="Sync" /> },
    ],
  },

  // ── Fallbacks ─────────────────────────────────────────────────────────────
  { path: '/', element: <Navigate to="/dashboard" replace /> },
  { path: '*', element: <Navigate to="/dashboard" replace /> },
])
