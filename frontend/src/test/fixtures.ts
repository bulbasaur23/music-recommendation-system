import type { MapOut, ProfileOut, RecommendationsOut, SongOut } from '@/api/types'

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

/** A catalog song as the API returns it. */
export function songOut(id: number, title: string, artist: string, at: [number, number] | null = null): SongOut {
  return {
    track_id: id,
    itunes_track_id: 1000 + id,
    title,
    artist,
    album: null,
    itunes_genre: 'Rock',
    artwork_url: null,
    preview_url: null,
    track_view_url: null,
    map: at ? { x: at[0], y: at[1] } : null,
  }
}

/** A song's measured profile (the comparison sheet). `tempo` and `key` change those values;
 *  `percentile: null` is an empty catalog. */
export function profileOut(o: { tempo?: number; key?: string | null; chroma?: number[]; genres?: [string, number][]; seconds?: number | null; percentile?: number | null } = {}): ProfileOut {
  const pctOf = (fallback: number) => (o.percentile === undefined ? fallback : o.percentile)
  return {
    traits: [
      { name: 'tempo', label: 'Tempo', unit: 'BPM', value: o.tempo ?? 118, percentile: pctOf(61) },
      { name: 'brightness', label: 'Brightness', unit: 'Hz', value: 2140, percentile: pctOf(48) },
      { name: 'loudness', label: 'Loudness', unit: 'dB', value: -11.2, percentile: pctOf(70) },
      { name: 'loudness_range', label: 'Loudness range', unit: 'dB', value: 14.5, percentile: pctOf(35) },
      { name: 'beat_strength', label: 'Beat strength', unit: '', value: 1.42, percentile: pctOf(55) },
      { name: 'key_clarity', label: 'Key clarity', unit: '', value: 0.71, percentile: pctOf(80) },
    ],
    chroma: o.chroma ?? [0.9, 0.1, 0.5, 0.1, 0.6, 0.3, 0.2, 0.8, 0.1, 0.4, 0.1, 0.5],
    key: o.key === undefined ? 'G major' : o.key,
    genres: (o.genres ?? [['Pop', 0.61], ['Rock', 0.22], ['Dance', 0.07]]).map(([name, score]) => ({ name, score })),
    seconds_analysed: o.seconds === undefined ? 30 : o.seconds,
  }
}

const PARTS = ['timbre', 'rhythm', 'harmony', 'dynamics', 'genre', 'clap'] as const

/** A /api/recommendations answer: each match with its overall score and six part scores. */
export function recommendationsOut(matches: { song: SongOut; score: number; parts: number[] }[]): RecommendationsOut {
  return {
    groups: [...PARTS],
    results: matches.map((m, i) => ({ song: m.song, score: m.score, breakdown: Object.fromEntries(PARTS.map((g, j) => [g, m.parts[j]])), profile: profileOut({ tempo: 124 + i, key: 'C major' }) })),
    query_profile: profileOut(),
  }
}

export const BLUE_SKY_MATCHES = recommendationsOut([
  { song: songOut(2, 'Golden Slumbers', 'The Beatles', [0.3, 0.4]), score: 0.449, parts: [0.143, 0.584, 0.419, 0.854, 0.295, 0.396] },
  { song: songOut(3, 'Be Her', 'Ibeyi', [0.6, 0.2]), score: 0.435, parts: [0.2, 0.5, 0.4, 0.6, 0.3, 0.6] },
  { song: songOut(4, 'Easy Lover', 'Philip Bailey', [0.7, 0.7]), score: 0.406, parts: [0.1, 0.4, 0.4, 0.9, 0.3, 0.3] },
])

/** Ten matches for Mr. Blue Sky (the home page's staff). The first three are BLUE_SKY_MATCHES'. */
export const TEN_MATCHES = recommendationsOut([
  { song: songOut(2, 'Golden Slumbers', 'The Beatles', [0.3, 0.4]), score: 0.449, parts: [0.143, 0.584, 0.419, 0.854, 0.295, 0.396] },
  { song: songOut(3, 'Be Her', 'Ibeyi', [0.6, 0.2]), score: 0.435, parts: [0.2, 0.5, 0.4, 0.6, 0.3, 0.6] },
  { song: songOut(4, 'Easy Lover', 'Philip Bailey', [0.7, 0.7]), score: 0.406, parts: [0.1, 0.4, 0.4, 0.9, 0.3, 0.3] },
  ...['Give Me the Night', 'Pass The Dutchie', 'Lovely Day', 'September', 'Rasputin', 'Kiss', 'Africa'].map((title, i) => ({
    song: songOut(5 + i, title, `Artist ${i + 4}`, [0.1 * i, 0.5] as [number, number]),
    score: 0.4 - i * 0.02,
    parts: [0.3, 0.4, 0.2, 0.5, 0.3, 0.4],
  })),
])
