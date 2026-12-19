import type { MapSongs } from '@/api/types'

/** The hero's example: the first tour song in the map sample (famous artists' top 10 and
 *  charting songs come first in it), else the first song, else none. */
export function pickExample(songs: MapSongs): number | undefined {
  const i = songs.tour.indexOf(true)
  return i >= 0 ? songs.id[i] : songs.id[0]
}

export const RANKS = ['Closest match', '2nd closest', '3rd closest', '4th closest', '5th closest', '6th closest', '7th closest', '8th closest', '9th closest', '10th closest']
export const PART_NAMES: Record<string, string> = {
  timbre: 'Timbre',
  rhythm: 'Rhythm',
  harmony: 'Harmony',
  dynamics: 'Dynamics',
  genre: 'Genre',
  clap: 'Overall sound',
}
export const PARTS = Object.keys(PART_NAMES)
export const pct = (v: number) => `${Math.round(v * 100)}%`
