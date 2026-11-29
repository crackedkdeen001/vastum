import { useAuthStore } from '@/stores/authStore'
import type { Role } from '@/stores/authStore'

export function useRole(): Role | null {
  return useAuthStore(s => s.role)
}

export function useHasRole(...roles: Role[]): boolean {
  const role = useAuthStore(s => s.role)
  return role !== null && roles.includes(role)
}
