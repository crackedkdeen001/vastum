import { useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuthStore } from '@/stores/authStore'

export function useAuth() {
  const user = useAuthStore(s => s.user)
  const role = useAuthStore(s => s.role)
  const isAuthenticated = useAuthStore(s => s.isAuthenticated)
  const clearAuth = useAuthStore(s => s.clearAuth)
  const navigate = useNavigate()

  const signOut = useCallback(async () => {
    // TODO T-SETUP-05: await outboxIsEmpty() — warn user if pending ops exist before clearing
    clearAuth()
    navigate('/login', { replace: true })
  }, [clearAuth, navigate])

  return { user, role, isAuthenticated, signOut }
}
