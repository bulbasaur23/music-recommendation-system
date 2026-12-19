import type { MapSongs } from '@/api/types'

/** The hero's example: the first tour song in the map sample (famous artists' top 10 and
 *  charting songs come first in it), else the first song, else none. */
export function pickExample(songs: MapSongs): number | undefined {
  const i = songs.tour.indexOf(true)
  return i >= 0 ? songs.id[i] : songs.id[0]
}

export { PART_NAMES, PARTS, pct, RANKS } from '@/routes/search/parts'
