import { useQuery } from '@tanstack/react-query'
import { itemsApi, type ItemOut } from '@/api/items'

export function useItems(limit = 200) {
  return useQuery({
    queryKey: ['items', { limit }],
    queryFn: () => itemsApi.list({ limit }),
    staleTime: 1000 * 60 * 5,
  })
}

export function useItemMap(): Map<string, ItemOut> {
  const { data } = useItems()
  return new Map((data?.items ?? []).map(it => [it.id, it]))
}
