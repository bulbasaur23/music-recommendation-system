/** Geometry of the match staff: five lines, a score sets a note's height on them. */

const TOP = 0.18 // top line, as a share of the height
const BOTTOM = 0.82 // bottom line

/** The five staff lines' y positions, top to bottom. */
export function staffLines(height: number): number[] {
  const top = height * TOP
  const gap = (height * (BOTTOM - TOP)) / 4
  return [0, 1, 2, 3, 4].map((i) => top + i * gap)
}

/** One point per score: x by rank (equal gaps, half a gap at each end), y by score
 *  (1 on the top line, 0 or below on the bottom line). */
export function notePositions(scores: number[], width: number, height: number): { x: number; y: number }[] {
  const n = scores.length
  if (n === 0) return []
  const step = width / n
  const top = height * TOP
  const bottom = height * BOTTOM
  return scores.map((s, i) => {
    const v = Math.min(1, Math.max(0, s))
    return { x: step * (i + 0.5), y: bottom - v * (bottom - top) }
  })
}
