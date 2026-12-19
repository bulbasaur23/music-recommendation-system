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

/** One plain line per part: what that group of measurements covers
 *  (backend/app/audio/features.py, genre_prompts.py). */
export const PART_HINTS: Record<string, string> = {
  timbre: 'The colour of the sound: which instruments, how bright or rough.',
  rhythm: 'Tempo, and how strong and regular the beat is.',
  harmony: 'The notes and chords used, and the key.',
  dynamics: 'How loud, and how much the loudness changes.',
  genre: "The CLAP model's guess at the style.",
  clap: "The CLAP model's sense of the whole recording.",
}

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

/** "Most alike in X (a%), least in Y (b%)." over the parts switched on. */
export function liner(breakdown: Record<string, number>, on: string[]): string {
  if (on.length === 1) return `Only ${PART_NAMES[on[0]].toLowerCase()} is switched on.`
  const best = on.reduce((a, g) => (breakdown[g] > breakdown[a] ? g : a), on[0])
  const worst = on.reduce((a, g) => (breakdown[g] < breakdown[a] ? g : a), on[0])
  const shown = (v: number) => (v < 0 ? 'below zero' : pct(v)) // the bars show below-zero parts as 0%
  return `Most alike in ${PART_NAMES[best].toLowerCase()} (${shown(breakdown[best])}), least in ${PART_NAMES[worst].toLowerCase()} (${shown(breakdown[worst])}).`
}
