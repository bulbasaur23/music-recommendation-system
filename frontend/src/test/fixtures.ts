import type { MapOut } from '@/api/types'

type Song = { id: number; x: number; y: number; nearest: number | null; title: string; artist: string; genre: string | null; tour?: boolean }

/** A /api/map answer from a short list of songs. */
export function mapOut(songs: Song[], total = songs.length): MapOut {
  return {
    total,
    computed_at: songs.length ? '2026-12-17T08:00:00Z' : null,
    songs: {
      id: songs.map((s) => s.id),
      x: songs.map((s) => s.x),
      y: songs.map((s) => s.y),
      nearest: songs.map((s) => s.nearest),
      title: songs.map((s) => s.title),
      artist: songs.map((s) => s.artist),
      artwork_url: songs.map(() => null),
      itunes_genre: songs.map((s) => s.genre),
      tour: songs.map((s) => s.tour ?? false),
    },
  }
}

export const FOUR_SONGS = mapOut([
  { id: 1, x: 0.2, y: 0.3, nearest: 2, title: 'Mr. Blue Sky', artist: 'Electric Light Orchestra', genre: 'Rock', tour: true },
  { id: 2, x: 0.25, y: 0.35, nearest: 1, title: 'Not Today', artist: 'Someone', genre: 'Pop' },
  { id: 3, x: 0.8, y: 0.7, nearest: 4, title: 'So What', artist: 'Miles Davis', genre: 'Jazz' },
  { id: 4, x: 0.75, y: 0.8, nearest: 3, title: 'Blue in Green', artist: 'Miles Davis', genre: 'Anime' },
])
