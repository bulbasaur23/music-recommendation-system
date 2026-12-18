import { useQuery } from '@tanstack/react-query'
import { apiGet } from './client'
import type { MapOut, ReadyOut, RecommendationsOut } from './types'

const FIVE_MINUTES = 5 * 60_000

/** The song map. It only changes when the worker lays the catalog out again. */
export function useMap() {
  return useQuery({
    queryKey: ['map'],
    queryFn: () => apiGet<MapOut>('/api/map'),
    staleTime: FIVE_MINUTES,
  })
}

/** Is the server ready (database up, CLAP and the index loaded)? Asks every 3 s until it is. */
export function useReady() {
  return useQuery({
    queryKey: ['ready'],
    queryFn: () => apiGet<ReadyOut>('/api/ready'),
    retry: false,
    refetchInterval: (query) => (query.state.data?.status === 'ready' ? false : 3000),
  })
}

/** Recommendations for a catalog song. `touch: false` for the site's own examples, so they
 *  don't count as use (eviction keeps used songs). */
export function useRecommendations(trackId: number | undefined, { k = 10, touch = true, groups }: { k?: number; touch?: boolean; groups?: string[] } = {}) {
  return useQuery({
    queryKey: ['recommendations', trackId, k, touch, groups?.join(',') ?? 'all'],
    queryFn: () =>
      apiGet<RecommendationsOut>('/api/recommendations', {
        track_id: trackId!,
        k,
        touch,
        ...(groups ? { groups: groups.join(',') } : {}),
      }),
    enabled: trackId !== undefined,
    staleTime: FIVE_MINUTES,
  })
}
