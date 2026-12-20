import { PARTS } from './parts'

/** Stage 7: ways people think about "alike", each a set of parts switched on.
 *  Parts are in the API's order (PARTS), so they compare with the address's `parts=`. */
export const PRESETS = [
  { id: 'vibe', label: 'Same vibe', parts: ['genre', 'clap'] },
  { id: 'groove', label: 'Same groove', parts: ['rhythm', 'dynamics'] },
  { id: 'harmony', label: 'Same harmony', parts: ['timbre', 'harmony'] },
  { id: 'all', label: 'Everything', parts: [...PARTS] },
] as const satisfies readonly { id: string; label: string; parts: readonly string[] }[]

export type PresetId = (typeof PRESETS)[number]['id']

/** The preset whose parts are exactly the ones switched on (order doesn't matter), or null. */
export function presetOf(on: string[]): PresetId | null {
  const set = new Set(on)
  const hit = PRESETS.find((p) => p.parts.length === set.size && p.parts.every((part) => set.has(part)))
  return hit ? hit.id : null
}
