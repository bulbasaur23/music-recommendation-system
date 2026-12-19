import type { ProfileOut, TraitOut } from '@/api/types'
import { PART_NAMES } from '@/routes/search/parts'

/** Why two songs sound alike, part by part, said twice: in simple words, then in musical terms
 *  with the values measured in both songs (the sheet's "Why they match" tab, stage 5 Task 8).
 *  Values read "this match vs your song". */
export type Level = 'very alike' | 'fairly alike' | 'not alike'
export type PartLine = { part: string; name: string; score: number; shown: string; level: Level; simple: string; musical: string }
export type Explanation = { alike: PartLine[]; least: PartLine | null }
export type ExplainPair = { you: ProfileOut; match: ProfileOut; breakdown: Record<string, number>; youName: string; matchName: string }

const NEAR = 10 // catalog percentiles this close count as "about the same"
const FAR = 40 // this far apart counts as clearly different
const TEMPO_SLACK = 0.06 // ±6%, also at half or double speed
const MINUS = '−'
const NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']

export function levelOf(score: number): Level {
  return score >= 0.6 ? 'very alike' : score >= 0.3 ? 'fairly alike' : 'not alike'
}

const percent = (v: number) => `${Math.round(v * 100)}%`.replace('-', MINUS)
const keyName = (key: string) => key.replace('#', '♯')

/** "−15.6 dB", "2,628 Hz", "172 BPM", "1.35" */
function show(t: TraitOut): string {
  const digits = t.unit === 'dB' ? 1 : t.unit === '' ? 2 : 0
  const n = t.value.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits }).replace('-', MINUS)
  return t.unit ? `${n} ${t.unit}` : n
}
/** "112 vs 172 BPM" */
const versus = (a: TraitOut, b: TraitOut) => `${show(a)} vs ${show(b)}`.replace(/ (BPM|dB|Hz) vs /, ' vs ')

/** Same key, or a major key and its relative minor (C major and A minor share every note). */
function keysFit(a: string, b: string): 'same' | 'related' | null {
  if (a === b) return 'same'
  const [ta, ma] = a.split(' ')
  const [tb, mb] = b.split(' ')
  const ia = NOTES.indexOf(ta)
  const ib = NOTES.indexOf(tb)
  if (ia < 0 || ib < 0 || ma === mb) return null
  const minor = ma === 'minor' ? ia : ib
  const major = ma === 'major' ? ia : ib
  return (minor + 3) % 12 === major ? 'related' : null
}

/** 1 = same tempo, 0.5 or 2 = half or double time, null = neither */
function tempoFit(a: number, b: number): 1 | 0.5 | 2 | null {
  if (!a || !b) return null
  for (const f of [1, 0.5, 2] as const) if (Math.abs(b / (a * f) - 1) <= TEMPO_SLACK) return f
  return null
}

const genres = (p: ProfileOut) => p.genres.slice(0, 3).map((g) => `${g.name} ${Math.round(g.score * 100)}%`).join(', ')

function line(part: string, score: number, pair: ExplainPair): PartLine {
  const { you, match, matchName } = pair
  const alike = levelOf(score) !== 'not alike'
  const mine = new Map(you.traits.map((t) => [t.name, t]))
  const theirs = new Map(match.traits.map((t) => [t.name, t]))
  const both = (name: string) => {
    const a = theirs.get(name)
    const b = mine.get(name)
    return a && b ? ([a, b] as const) : null
  }
  const gap = (name: string) => {
    const p = both(name)
    return p && p[0].percentile != null && p[1].percentile != null ? Math.abs(p[0].percentile - p[1].percentile) : null
  }
  const higher = (name: string) => {
    const p = both(name)
    return p ? p[0].value > p[1].value : false
  }
  const values = (...names: [string, string][]) =>
    names
      .map(([n, label]) => {
        const p = both(n)
        return p ? `${label} ${versus(p[0], p[1])}` : null
      })
      .filter(Boolean)
      .join('; ')

  let simple: string
  let method: string
  let measured: string
  switch (part) {
    case 'timbre': {
      const g = gap('brightness')
      const tail = g !== null && g >= FAR ? `, though ${matchName} sounds ${higher('brightness') ? 'brighter' : 'darker'}` : ''
      simple = alike ? `Their sound colour is close: a similar mix of instruments${tail}.` : 'Their sound colour is different: other instruments, or a brighter or darker mix.'
      method = 'MFCCs and spectral shape'
      measured = values(['brightness', 'Brightness'])
      break
    }
    case 'rhythm': {
      const p = both('tempo')
      const fit = p ? tempoFit(p[1].value, p[0].value) : null
      const tempo = fit === 1 ? ', at the same tempo' : fit ? `, one at ${fit === 2 ? 'double' : 'half'} the speed of the other` : p ? `, though ${matchName} is ${higher('tempo') ? 'faster' : 'slower'}` : ''
      simple = `${alike ? 'A similar feel to the beat' : 'The beat feels different'}${tempo}.`
      method = 'tempo, onset strength and the tempogram'
      measured = values(['tempo', 'Tempo'], ['beat_strength', 'beat strength'])
      break
    }
    case 'harmony': {
      const fit = you.key && match.key ? keysFit(match.key, you.key) : null
      const keys = match.key && you.key ? `${keyName(match.key)} vs ${keyName(you.key)}` : null
      if (alike)
        simple = `They're built from similar notes and chords${fit === 'same' ? `, both in ${keyName(you.key!)}` : fit === 'related' ? `, in related keys (${keyName(match.key!)} and ${keyName(you.key!)} share their notes)` : ''}.`
      else if (fit === 'related') simple = `Their keys share their notes (${keyName(match.key!)} and ${keyName(you.key!)}), but the chords and how much each note is used differ.`
      else simple = `They're built from different notes and chords${keys && fit !== 'same' ? `: ${keys}` : ''}.`
      method = 'chroma (how much of each of the 12 notes) and tonnetz (how the chords relate)'
      measured = [keys ? `Keys ${keys}` : null, values(['key_clarity', 'key clarity']) || null].filter(Boolean).join('; ')
      break
    }
    case 'dynamics': {
      const g = gap('loudness')
      if (alike) simple = g !== null && g <= NEAR ? "They're about as loud as each other." : 'Their loudness rises and falls in a similar way.'
      else simple = g !== null && g >= FAR ? `${matchName} is ${higher('loudness') ? 'louder' : 'quieter'}, and its loudness behaves differently.` : 'Their loudness behaves differently.'
      method = 'loudness (RMS) and how much it changes'
      measured = values(['loudness', 'Loudness'], ['loudness_range', 'loudness range'])
      break
    }
    case 'genre': {
      const a = match.genres[0]?.name
      const b = you.genres[0]?.name
      if (alike) simple = a && a === b ? `The style model hears both as ${a}.` : 'The style model hears a similar mix of styles in both.'
      else simple = a && b && a !== b ? `The style model hears different styles: ${a} and ${b}.` : 'The style model hears different mixes of styles.'
      method = "CLAP's zero-shot genre scores"
      measured = match.genres.length && you.genres.length ? `Top guesses: ${genres(match)} vs ${genres(you)}` : ''
      break
    }
    default: {
      simple = `The model's overall impression of the two recordings is ${alike ? 'close' : 'not close'}.`
      method = 'cosine similarity of the two CLAP audio embeddings (512 numbers each)'
      measured = ''
    }
  }
  const name = PART_NAMES[part] ?? part
  const shown = percent(Math.max(0, score))
  const head = score < 0 ? `${name} ${percent(score)}, shown as ${shown}` : `${name} ${shown}`
  return { part, name, score, shown, level: levelOf(score), simple, musical: `${head}: ${method}.${measured ? ` ${measured}.` : ''}` }
}

/** The (up to) three most alike parts switched on, strongest first, then the least alike one. */
export function explain(pair: ExplainPair, on: string[]): Explanation {
  const parts = on.filter((p) => p in pair.breakdown).sort((a, b) => pair.breakdown[b] - pair.breakdown[a])
  if (parts.length === 0) return { alike: [], least: null }
  if (parts.length === 1) return { alike: [line(parts[0], pair.breakdown[parts[0]], pair)], least: null }
  const worst = parts[parts.length - 1]
  const top = parts.slice(0, Math.min(3, parts.length - 1))
  return { alike: top.map((p) => line(p, pair.breakdown[p], pair)), least: line(worst, pair.breakdown[worst], pair) }
}
