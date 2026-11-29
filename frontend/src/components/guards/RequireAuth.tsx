import { type ReactNode, useEffect } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { useAuthStore } from '@/stores/authStore'
import { isTokenExpired } from '@/lib/jwt'

export function RequireAuth({ children }: { children: ReactNode }) {
  const isAuthenticated = useAuthStore(s => s.isAuthenticated)
  const accessToken = useAuthStore(s => s.accessToken)
  const clearAuth = useAuthStore(s => s.clearAuth)
  const location = useLocation()

  const tokenExpired = accessToken ? isTokenExpired(accessToken) : false

  useEffect(() => {
    if (isAuthenticated && tokenExpired) clearAuth()
  }, [isAuthenticated, tokenExpired, clearAuth])

  if (!isAuthenticated || tokenExpired) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  return <>{children}</>
}
