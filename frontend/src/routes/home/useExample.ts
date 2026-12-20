import { useMemo } from 'react'
import { useMap, useMapCatchUp, useRecommendations } from '@/api/hooks'
import type { MapSongs, RecommendationsOut, SongOut } from '@/api/types'
import type { Point } from '@/map/MiniMap'
import { pickExample } from './exampleSong'

export type Example =
  | { state: 'loading' | 'error' | 'empty' | 'no-matches'; total?: number }
  | { state: 'ready'; you: SongOut; recs: RecommendationsOut; songs: MapSongs; total: number; at?: Point; placed: Point[] }

/** One catalog song and its ten closest matches: the single source for every home section.
 *  Asks with touch=false, so showing it doesn't count as anyone using those songs. */
export function useExample(): Example {
  const map = useMap()
  const songs = map.data?.songs
  const exampleId = songs ? pickExample(songs) : undefined
  const recs = useRecommendations(exampleId === undefined ? undefined : { trackId: exampleId }, { k: 10, touch: false })
  useMapCatchUp(recs.data?.map_computed_at) // matches placed on a newer layout: fetch that map
  // Same objects between renders, so the map draws once per change
  const at = useMemo(() => {
    const i = songs && exampleId !== undefined ? songs.id.indexOf(exampleId) : -1
    return songs && i >= 0 ? { x: songs.x[i], y: songs.y[i] } : undefined
  }, [songs, exampleId])
  const placed = useMemo(() => recs.data?.results.flatMap((m) => (m.song.map ? [m.song.map] : [])) ?? [], [recs.data])

  const total = map.data?.total
  // A failed refresh keeps the data it had (TanStack v5): only an error with nothing to show counts
  if ((map.isError && !map.data) || (recs.isError && !recs.data)) return { state: 'error', total }
  if (map.isPending || (exampleId !== undefined && recs.isPending)) return { state: 'loading', total }
  if (!songs || exampleId === undefined) return { state: 'empty', total }
  if (!recs.data?.results.length) return { state: 'no-matches', total }
  const i = songs.id.indexOf(exampleId)
  const fromMap: SongOut = {
    track_id: exampleId,
    itunes_track_id: 0,
    title: songs.title[i],
    artist: songs.artist[i],
    album: null,
    itunes_genre: songs.itunes_genre[i],
    artwork_url: songs.artwork_url[i],
    preview_url: null,
    track_view_url: null,
    map: at ?? null,
  }
  // The answer's own record of the song has its Apple Music link; the map gives the rest
  const you = recs.data.query ? { ...recs.data.query, map: at ?? recs.data.query.map } : fromMap
  return { state: 'ready', you, recs: recs.data, songs, total: total ?? songs.id.length, at, placed }
}

/** "ten" for ten, the digit otherwise ("The 3 closest matches"). */
export const howMany = (n: number) => (n === 10 ? 'ten' : String(n))
