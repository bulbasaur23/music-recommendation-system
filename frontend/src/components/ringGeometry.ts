import { NOTES } from '@/sheet/format'

/** Pitch classes in circle-of-fifths order from C: neighbours on the ring are related keys. */
export const FIFTHS = [0, 7, 2, 9, 4, 11, 6, 1, 8, 3, 10, 5] as const

/** One bar per note, round the circle of fifths: C at 0°, then 30° per step clockwise.
 *  `length` is the note's share of `peak` (the pair's strongest note), so two songs share a scale. */
export function ringBars(chroma: number[], peak: number): { note: string; angle: number; length: number }[] {
  return FIFTHS.map((pc, i) => ({
    note: NOTES[pc],
    angle: i * 30,
    length: peak > 0 ? Math.max(0, Math.min(1, (chroma[pc] ?? 0) / peak)) : 0,
  }))
}
