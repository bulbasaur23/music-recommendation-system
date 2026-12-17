import { useQuery } from '@tanstack/react-query'
import { apiGet } from './client'
import type { MapOut, ReadyOut } from './types'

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
