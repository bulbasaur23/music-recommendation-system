import { NOTES } from '@/sheet/format'

/** Pitch classes in circle-of-fifths order from C: neighbours on the ring are related keys. */
export const FIFTHS = [0, 7, 2, 9, 4, 11, 6, 1, 8, 3, 10, 5] as const

const SHORTEST = 0.08 // a note at the floor still shows as a stub

/** One bar per note, round the circle of fifths: C at 0°, then 30° per step clockwise.
 *  Without `floor`, `length` is the note's share of `peak` (the pair's strongest note). With a
 *  `floor` (the pair's quietest note) it runs from 0.08 at the floor to 1 at the peak: real
 *  pitch profiles are flat (every note 60–100% of the strongest), so shares alone all look full. */
export function ringBars(chroma: number[], peak: number, floor = 0): { note: string; angle: number; length: number }[] {
  const span = peak - floor
  return FIFTHS.map((pc, i) => {
    const v = chroma[pc] ?? 0
    let length = 0
    if (span > 0) length = floor > 0 ? SHORTEST + (1 - SHORTEST) * ((v - floor) / span) : v / peak
    return { note: NOTES[pc], angle: i * 30, length: Math.max(0, Math.min(1, length)) }
  })
}
