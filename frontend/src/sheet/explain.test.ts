import type { ProfileOut } from '@/api/types'
import { profileOut } from '@/test/fixtures'
import { explain } from './explain'

/** A profile with chosen values and catalog percentiles per trait. */
function prof(over: Record<string, [number, number]>, rest: Partial<Pick<ProfileOut, 'key' | 'genres'>> = {}): ProfileOut {
  const p = profileOut()
  return { ...p, ...rest, traits: p.traits.map((t) => (over[t.name] ? { ...t, value: over[t.name][0], percentile: over[t.name][1] } : t)) }
}
const ALL = ['timbre', 'rhythm', 'harmony', 'dynamics', 'genre', 'clap']
const BREAKDOWN = { timbre: 0.52, rhythm: 0.49, harmony: -0.24, dynamics: 0.92, genre: 0.47, clap: 0.28 }
const YOU = prof({ tempo: [172, 98], loudness: [-17.6, 45], loudness_range: [10.5, 42], brightness: [2047, 50] }, { key: 'F major' })
const MATCH = prof({ tempo: [112, 60], loudness: [-18.2, 41], loudness_range: [11.9, 50], brightness: [2628, 80] }, { key: 'G# major' })
const PAIR = { you: YOU, match: MATCH, breakdown: BREAKDOWN, youName: 'Mr. Blue Sky', matchName: 'Give Me the Night' }

test('the three most alike parts switched on, strongest first, then the least alike', () => {
  const e = explain(PAIR, ALL)
  expect(e.alike.map((l) => l.part)).toEqual(['dynamics', 'timbre', 'rhythm'])
  expect(e.least?.part).toBe('harmony')
  expect(e.alike.map((l) => l.level)).toEqual(['very alike', 'fairly alike', 'fairly alike'])
  expect(e.least?.level).toBe('not alike')
})

test('only parts switched on are explained', () => {
  const e = explain(PAIR, ['harmony', 'genre'])
  expect(e.alike.map((l) => l.part)).toEqual(['genre'])
  expect(e.least?.part).toBe('harmony')
  expect(explain(PAIR, ['rhythm']).least).toBeNull()
  expect(explain(PAIR, ['rhythm']).alike.map((l) => l.part)).toEqual(['rhythm'])
})

test('each part says it twice: in simple words, then with the measured values', () => {
  const dyn = explain(PAIR, ALL).alike[0]
  expect(dyn.simple).toBe("They're about as loud as each other.")
  expect(dyn.musical).toBe('Dynamics 92%: loudness (RMS) and how much it changes. Loudness −18.2 vs −17.6 dB; loudness range 11.9 vs 10.5 dB.')
  const rhythm = explain(PAIR, ALL).alike[2]
  expect(rhythm.simple).toBe('A similar feel to the beat, though Give Me the Night is slower.')
  expect(rhythm.musical).toContain('Tempo 112 vs 172 BPM')
})

test('a score below zero shows as 0%, with the real value in the musical line', () => {
  const h = explain(PAIR, ALL).least!
  expect(h.shown).toBe('0%')
  expect(h.musical.startsWith('Harmony −24%, shown as 0%:')).toBe(true)
  expect(h.simple).toBe("They're built from different notes and chords: G♯ major vs F major.")
})

test('same and related keys, and tempo at half or double time, are named', () => {
  const sameKey = explain({ ...PAIR, breakdown: { ...BREAKDOWN, harmony: 0.7 }, match: { ...MATCH, key: 'F major' } }, ['harmony'])
  expect(sameKey.alike[0].simple).toBe("They're built from similar notes and chords, both in F major.")
  const related = explain({ ...PAIR, breakdown: { ...BREAKDOWN, harmony: 0.7 }, match: { ...MATCH, key: 'D minor' } }, ['harmony'])
  expect(related.alike[0].simple).toBe("They're built from similar notes and chords, in related keys (D minor and F major share their notes).")
  const half = explain({ ...PAIR, match: prof({ tempo: [87, 5] }) }, ['rhythm'])
  expect(half.alike[0].simple).toBe('A similar feel to the beat, one at half the speed of the other.')
})

test('genre and overall sound say what the model heard', () => {
  const g = explain({ ...PAIR, breakdown: { ...BREAKDOWN, genre: 0.8 } }, ['genre'])
  expect(g.alike[0].simple).toBe('The style model hears both as Pop.')
  expect(g.alike[0].musical).toBe("Genre 80%: CLAP's zero-shot genre scores. Top guesses: Pop 61%, Rock 22%, Dance 7% vs Pop 61%, Rock 22%, Dance 7%.")
  const c = explain(PAIR, ['clap'])
  expect(c.alike[0].simple).toBe("The model's overall impression of the two recordings is not close.")
  expect(c.alike[0].musical).toBe('Overall sound 28%: cosine similarity of the two CLAP audio embeddings (512 numbers each).')
})

test('final review: relative keys that score low are not called "different notes"', () => {
  const e = explain({ ...PAIR, match: { ...MATCH, key: 'D minor' } }, ['harmony'])
  expect(e.alike[0].simple).toBe('Their keys share their notes (D minor and F major), but the chords and how much each note is used differ.')
})
