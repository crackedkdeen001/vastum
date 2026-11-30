import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App'
import { useAuthStore } from '@/stores/authStore'

// In demo mode, pre-seed the auth store so RequireAuth passes without a real login.
// The token has no `exp` field so isTokenExpired() returns false (never expires).
if (import.meta.env.VITE_DEMO_MODE === 'true') {
  const { isAuthenticated, setAuth } = useAuthStore.getState()
  if (!isAuthenticated) {
    setAuth(
      { id: 'user-demo', fullName: 'Dr. Adaeze Okafor', email: 'demo@vastum.ng', facilityId: 'facility-vastum-demo' },
      'admin',
      'eyJhbGciOiJub25lIn0.eyJzdWIiOiJ1c2VyLWRlbW8ifQ.demo-sig',
      'demo-refresh-token',
    )
  }
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
