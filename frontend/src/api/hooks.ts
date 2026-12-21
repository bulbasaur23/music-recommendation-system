import { queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { ApiError, apiGet, apiPost } from './client'
import { useServerAwake } from './serverAwake'
import type { AnalyzeOut, MapOut, RecommendationsOut, SearchOut } from './types'

const FIVE_MINUTES = 5 * 60_000

/** While the server is still starting (503 `starting`), ask again every 3 s, for up to a minute. */
const whileStarting = (failures: number, error: Error) => error instanceof ApiError && error.code === 'starting' && failures < 20
const STARTING_DELAY = 3000

/** "busy" (the server is analysing other songs) is asked again 3 times, 3 s apart, before
 *  the page shows it. "rate_limited" and every other answer are shown at once. Tests set
 *  `busyRetryMs` low. */
export const timing = { busyRetryMs: 3000 }
const busyRetry = {
  retry: (failures: number, error: ApiError) => error.code === 'busy' && failures < 3,
  retryDelay: () => timing.busyRetryMs,
}

const mapQuery = (layout?: string) => ({
  queryKey: ['map'],
  // `v` only makes the address new, so the browser's 5-minute copy isn't reused
  queryFn: () => apiGet<MapOut>('/api/map', layout ? { v: layout } : undefined),
  staleTime: FIVE_MINUTES,
  retry: whileStarting,
  retryDelay: STARTING_DELAY,
})

/** Nothing is asked of the API until it is awake (Task 11: it sleeps when idle). */
const useAwake = () => useServerAwake().state === 'awake'

/** The song map. It only changes when the worker lays the catalog out again. */
export function useMap() {
  return useQuery({ ...mapQuery(), enabled: useAwake() })
}

/** Recommendations name the layout their map points come from. When that layout is newer
 *  than the map in hand (a crawl laid the catalog out again), fetch the map again, so the
 *  points and the map underneath line up. */
export function useMapCatchUp(layout: string | null | undefined) {
  const client = useQueryClient()
  const held = useQuery({ ...mapQuery(), enabled: false }).data?.computed_at
  const behind = !!layout && !!held && Date.parse(layout) > Date.parse(held)
  useEffect(() => {
    if (behind && layout) client.fetchQuery({ ...mapQuery(layout), staleTime: 0 }).catch(() => {}) // the map keeps its error state
  }, [behind, layout, client])
}

/** What to recommend from: a catalog song, or an analysis kept in the server's memory (an
 *  iTunes song that wasn't stored, or an upload). */
export type Target = { trackId: number } | { analysisId: string }

/** Recommendations. `touch: false` for the site's own examples, so they don't count as use
 *  (eviction keeps used songs). Changing the parts keeps the previous list on screen until
 *  the new one arrives, so the list re-orders instead of blinking. */
export function useRecommendations(target: Target | undefined, { k = 10, touch = true, groups }: { k?: number; touch?: boolean; groups?: string[] } = {}) {
  const id = target === undefined ? undefined : 'trackId' in target ? { track_id: target.trackId } : { analysis_id: target.analysisId }
  const awake = useAwake()
  return useQuery({
    queryKey: ['recommendations', id, k, touch, groups?.join(',') ?? 'all'],
    queryFn: () =>
      apiGet<RecommendationsOut>('/api/recommendations', {
        ...id,
        k,
        touch,
        ...(groups ? { groups: groups.join(',') } : {}),
      }),
    enabled: id !== undefined && awake,
    staleTime: FIVE_MINUTES,
    // the old list stays while the same song is re-ranked; a different song starts empty
    placeholderData: (previous, previousQuery) => (JSON.stringify(previousQuery?.queryKey[1]) === JSON.stringify(id) ? previous : undefined),
    retry: whileStarting,
    retryDelay: STARTING_DELAY,
  })
}

/** Catalog songs (and iTunes songs when the catalog has too few) for a title or artist.
 *  No retries: "not found" is an answer, and iTunes has a small shared budget. */
export function searchOptions(text: string) {
  const q = text.trim()
  return queryOptions({
    queryKey: ['search', q],
    queryFn: () => apiGet<SearchOut>('/api/search', { q }),
    staleTime: FIVE_MINUTES,
    retry: false,
  })
}

export function useSearch(text: string) {
  const awake = useAwake()
  return useQuery({ ...searchOptions(text), enabled: text.trim().length >= 2 && awake })
}

/** Analyse an iTunes song that isn't in the catalog (a few seconds of server work). */
export function useAnalyzeItunes() {
  const { whenAwake } = useServerAwake()
  return useMutation<AnalyzeOut, ApiError, number>({
    mutationFn: async (itunesTrackId) => {
      await whenAwake()
      return apiPost<AnalyzeOut>(`/api/analyze/itunes/${itunesTrackId}`)
    },
    ...busyRetry,
  })
}

/** Analyse an uploaded file for this visitor only: the server never stores it. */
export function useAnalyzeUpload() {
  const { whenAwake } = useServerAwake()
  return useMutation<AnalyzeOut, ApiError, File>({
    mutationFn: async (file) => {
      await whenAwake()
      const body = new FormData()
      body.append('file', file)
      return apiPost<AnalyzeOut>('/api/analyze/upload', body)
    },
    ...busyRetry,
  })
}
