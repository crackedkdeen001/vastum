import { type ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
import { useAuthStore } from '@/stores/authStore'
import type { Role } from '@/stores/authStore'

interface RequireRoleProps {
  children: ReactNode
  roles: Role[]
  fallback?: string
}

export function RequireRole({ children, roles, fallback = '/dashboard' }: RequireRoleProps) {
  const role = useAuthStore(s => s.role)

  if (!role || !roles.includes(role)) {
    return <Navigate to={fallback} replace />
  }

  return <>{children}</>
}
