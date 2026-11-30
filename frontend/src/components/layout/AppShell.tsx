import { useState } from 'react'
import { Outlet, NavLink } from 'react-router-dom'
import {
  PenLine, Package2, History, LayoutDashboard,
  Lightbulb, TrendingUp, Upload, Settings, RefreshCw,
  MoreHorizontal, LogOut, X, Bell,
  type LucideIcon,
} from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { AppSyncBadge } from '@/components/ui/SyncBadge'
import { useUnreadAlertCount } from '@/api/alerts'
import { cn } from '@/lib/cn'
import type { Role } from '@/stores/authStore'

// ─── Alerts bell ─────────────────────────────────────────────────────────────

function AlertsBell() {
  const count = useUnreadAlertCount().data ?? 0
  return (
    <div className="relative">
      <Bell className="h-[18px] w-[18px] text-text-muted" strokeWidth={1.5} />
      {count > 0 && (
        <span className="absolute -right-1.5 -top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-critical px-0.5 text-[9px] font-semibold leading-none text-white">
          {count > 99 ? '99+' : count}
        </span>
      )}
    </div>
  )
}

// ─── Nav item registry ────────────────────────────────────────────────────────

type NavItem = {
  path: string
  label: string
  Icon: LucideIcon
  roles: Role[]
}

const ALL_ITEMS: NavItem[] = [
  { path: '/log', label: 'Log', Icon: PenLine, roles: ['admin', 'logger'] },
  { path: '/stock', label: 'Stock', Icon: Package2, roles: ['admin', 'logger', 'viewer'] },
  { path: '/history', label: 'History', Icon: History, roles: ['admin', 'logger', 'viewer'] },
  { path: '/dashboard', label: 'Dashboard', Icon: LayoutDashboard, roles: ['admin', 'logger', 'viewer'] },
  { path: '/recommendations', label: 'Recommend.', Icon: Lightbulb, roles: ['admin', 'viewer'] },
  { path: '/analytics', label: 'Analytics', Icon: TrendingUp, roles: ['admin', 'viewer'] },
  { path: '/import', label: 'Import', Icon: Upload, roles: ['admin'] },
  { path: '/settings', label: 'Settings', Icon: Settings, roles: ['admin', 'logger', 'viewer'] },
  { path: '/sync', label: 'Sync', Icon: RefreshCw, roles: ['admin', 'logger', 'viewer'] },
]

function getNavItems(role: Role | null) {
  if (!role) return { all: [], primary: [], overflow: [] }
  const all = ALL_ITEMS.filter(item => item.roles.includes(role))
  return { all, primary: all.slice(0, 4), overflow: all.slice(4) }
}

// ─── Desktop sidebar ──────────────────────────────────────────────────────────

function SideNavItem({ item }: { item: NavItem }) {
  return (
    <NavLink
      to={item.path}
      className={({ isActive }) =>
        cn(
          'flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-colors',
          isActive
            ? 'bg-accent/10 font-medium text-accent'
            : 'text-text-secondary hover:bg-bg hover:text-ink'
        )
      }
    >
      <item.Icon className="h-[18px] w-[18px] shrink-0" strokeWidth={1.5} />
      {item.label}
    </NavLink>
  )
}

function Sidebar({
  items,
  user,
  onSignOut,
}: {
  items: NavItem[]
  user: { fullName: string } | null
  onSignOut: () => void
}) {
  return (
    <aside className="fixed left-0 top-0 hidden h-dvh w-60 flex-col border-r border-border bg-surface md:flex">
      {/* Logo */}
      <div className="flex items-center gap-3 border-b border-divider-subtle px-5 py-5">
        <img src="/favicon.svg" alt="Vastum" className="h-8 w-8" />
        <span className="font-grotesk text-lg font-medium text-ink">Vastum</span>
      </div>

      {/* Nav links */}
      <nav className="flex-1 overflow-y-auto px-3 py-4">
        <ul className="space-y-0.5">
          {items.map(item => (
            <li key={item.path}>
              <SideNavItem item={item} />
            </li>
          ))}
        </ul>
      </nav>

      {/* Sync badge + user footer */}
      <div className="space-y-3 border-t border-divider-subtle px-4 py-4">
        <AppSyncBadge />
        <div className="flex items-center justify-between gap-2">
          <span className="truncate text-sm text-ink">{user?.fullName}</span>
          <div className="flex shrink-0 items-center gap-1">
            <button
              className="rounded-lg p-1.5 text-text-muted transition-colors hover:bg-bg hover:text-ink"
              aria-label="Alerts"
            >
              <AlertsBell />
            </button>
            <button
              onClick={onSignOut}
              className="rounded-lg p-1.5 text-text-muted transition-colors hover:bg-bg hover:text-critical"
              aria-label="Sign out"
            >
              <LogOut className="h-4 w-4" strokeWidth={1.5} />
            </button>
          </div>
        </div>
      </div>
    </aside>
  )
}

// ─── Mobile header ────────────────────────────────────────────────────────────

function MobileHeader() {
  return (
    <header className="sticky top-0 z-10 flex h-14 items-center justify-between border-b border-border bg-surface px-4 md:hidden">
      <div className="flex items-center gap-2.5">
        <img src="/favicon.svg" alt="Vastum" className="h-7 w-7" />
        <span className="font-grotesk text-base font-medium text-ink">Vastum</span>
      </div>
      <div className="flex items-center gap-3">
        <AlertsBell />
        <AppSyncBadge />
      </div>
    </header>
  )
}

// ─── Mobile bottom nav ────────────────────────────────────────────────────────

function BottomNav({ primary, overflow }: { primary: NavItem[]; overflow: NavItem[] }) {
  const [moreOpen, setMoreOpen] = useState(false)

  return (
    <>
      {/* Tap-away overlay */}
      {moreOpen && (
        <div
          className="fixed inset-0 z-20 md:hidden"
          onClick={() => setMoreOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Overflow drawer (slides up above nav bar) */}
      {moreOpen && overflow.length > 0 && (
        <div className="fixed bottom-16 left-0 right-0 z-30 rounded-t-2xl border-t border-border bg-surface px-3 pb-2 pt-3 md:hidden">
          <div className="mb-2 flex items-center justify-between px-1">
            <span className="text-xs text-text-muted">More</span>
            <button
              onClick={() => setMoreOpen(false)}
              className="rounded-lg p-1 text-text-muted hover:text-ink"
              aria-label="Close more menu"
            >
              <X className="h-4 w-4" strokeWidth={1.5} />
            </button>
          </div>
          <ul className="grid grid-cols-4 gap-1">
            {overflow.map(item => (
              <li key={item.path}>
                <NavLink
                  to={item.path}
                  onClick={() => setMoreOpen(false)}
                  className={({ isActive }) =>
                    cn(
                      'flex flex-col items-center gap-1 rounded-xl px-2 py-3 text-[11px] transition-colors',
                      isActive ? 'bg-accent/5 text-accent' : 'text-text-secondary hover:bg-bg'
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      <item.Icon className="h-5 w-5" strokeWidth={isActive ? 2 : 1.5} />
                      {item.label}
                    </>
                  )}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Fixed tab bar */}
      <nav className="fixed bottom-0 left-0 right-0 z-10 flex h-16 border-t border-border bg-surface md:hidden">
        {primary.map(item => (
          <NavLink
            key={item.path}
            to={item.path}
            className="flex flex-1 flex-col items-center justify-center gap-1 py-2 text-[10px] leading-tight"
          >
            {({ isActive }) => (
              <>
                <item.Icon
                  className={cn(
                    'h-5 w-5 transition-colors',
                    isActive ? 'text-accent' : 'text-text-muted'
                  )}
                  strokeWidth={isActive ? 2 : 1.5}
                />
                <span className={cn('transition-colors', isActive ? 'text-accent' : 'text-text-muted')}>
                  {item.label}
                </span>
              </>
            )}
          </NavLink>
        ))}

        {overflow.length > 0 && (
          <button
            onClick={() => setMoreOpen(o => !o)}
            className={cn(
              'flex flex-1 flex-col items-center justify-center gap-1 py-2 text-[10px] leading-tight transition-colors',
              moreOpen ? 'text-accent' : 'text-text-muted'
            )}
            aria-label="More navigation items"
          >
            <MoreHorizontal
              className={cn('h-5 w-5', moreOpen ? 'text-accent' : 'text-text-muted')}
              strokeWidth={moreOpen ? 2 : 1.5}
            />
            More
          </button>
        )}
      </nav>
    </>
  )
}

// ─── Shell ────────────────────────────────────────────────────────────────────

export function AppShell() {
  const { user, role, signOut } = useAuth()
  const { all, primary, overflow } = getNavItems(role)

  return (
    <div className="min-h-dvh bg-bg font-jakarta text-ink">
      <Sidebar items={all} user={user} onSignOut={signOut} />
      <MobileHeader />

      <main className="pb-16 md:pb-0 md:pl-60">
        <Outlet />
      </main>

      <BottomNav primary={primary} overflow={overflow} />
    </div>
  )
}
