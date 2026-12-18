/** The six parts of the sound, in the API's order, with the names the site shows. */
export const PART_NAMES: Record<string, string> = {
  timbre: 'Timbre',
  rhythm: 'Rhythm',
  harmony: 'Harmony',
  dynamics: 'Dynamics',
  genre: 'Genre',
  clap: 'Overall sound',
}
export const PARTS = Object.keys(PART_NAMES)

export const RANKS = ['Closest match', '2nd closest', '3rd closest', '4th closest', '5th closest', '6th closest', '7th closest', '8th closest', '9th closest', '10th closest']

export const pct = (v: number) => `${Math.round(v * 100)}%`

/** `?parts=` → the parts switched on (fixed order); absent or nothing valid = all six. */
export function partsFromParam(value: string | null): string[] {
  const asked = new Set((value ?? '').split(','))
  const on = PARTS.filter((p) => asked.has(p))
  return on.length ? on : [...PARTS]
}

/** The parts switched on → `?parts=`; null when all six are on (the default, kept out of links). */
export function partsToParam(on: string[]): string | null {
  return on.length === PARTS.length ? null : PARTS.filter((p) => on.includes(p)).join(',')
}
