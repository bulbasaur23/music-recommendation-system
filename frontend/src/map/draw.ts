/**
 * Drawing the song map on a 2D canvas. Pure functions of (songs, theme, size), so the
 * style page's static preview and the hero's animated map (stage 2) share them.
 */
import type { MapSongs } from '@/api/types'
import { familyOf } from '@/theme/families'
import type { Theme } from '@/theme/palettes'

export type Size = { width: number; height: number }

export const PADDING = 12 // CSS px kept clear around the map so edge dots aren't clipped

/** A song's map position (0..1) -> canvas CSS px, one uniform scale (the layout's aspect). */
export function toCanvas(x: number, y: number, size: Size): [number, number] {
  const side = Math.min(size.width, size.height) - 2 * PADDING
  const left = (size.width - side) / 2
  const top = (size.height - side) / 2
  return [left + x * side, top + y * side]
}

export function songColour(genre: string | null, theme: Theme): string {
  const family = familyOf(genre)
  return family ? theme.families[family] : theme.other
}

/** Dots shrink as the map fills up, so 3,000 songs don't become one blob. */
export function dotRadius(count: number): number {
  return count > 1500 ? 1.6 : count > 300 ? 2.2 : 3.2
}

export function drawMap(ctx: CanvasRenderingContext2D, songs: MapSongs, theme: Theme, size: Size) {
  ctx.clearRect(0, 0, size.width, size.height)
  const row = new Map(songs.id.map((id, i) => [id, i]))

  // Each song's line to its closest match: faint, under the dots, in the secondary colour
  // (the style page's "Links and match lines" role). Darker than the text colour, so a
  // higher alpha gives a similar faintness.
  ctx.strokeStyle = theme.secondary
  ctx.globalAlpha = 0.35
  ctx.lineWidth = 1
  ctx.beginPath()
  songs.id.forEach((_, i) => {
    const j = songs.nearest[i] == null ? undefined : row.get(songs.nearest[i]!)
    if (j === undefined) return // no match, or the match isn't in this sample
    ctx.moveTo(...toCanvas(songs.x[i], songs.y[i], size))
    ctx.lineTo(...toCanvas(songs.x[j], songs.y[j], size))
  })
  ctx.stroke()

  ctx.globalAlpha = 0.9
  const r = dotRadius(songs.id.length)
  songs.id.forEach((_, i) => {
    const [cx, cy] = toCanvas(songs.x[i], songs.y[i], size)
    ctx.fillStyle = songColour(songs.itunes_genre[i], theme)
    ctx.beginPath()
    ctx.arc(cx, cy, r, 0, 2 * Math.PI)
    ctx.fill()
  })
  ctx.globalAlpha = 1
}
