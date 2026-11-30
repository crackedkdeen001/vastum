import { useQuery } from '@tanstack/react-query'
import { departmentsApi, type DepartmentOut } from '@/api/departments'

export function useDepartments() {
  return useQuery({
    queryKey: ['departments'],
    queryFn: () => departmentsApi.list({ limit: 200 }),
    staleTime: 1000 * 60 * 10,
  })
}

export function useDeptMap(): Map<string, DepartmentOut> {
  const { data } = useDepartments()
  return new Map((data?.items ?? []).map(d => [d.id, d]))
}
