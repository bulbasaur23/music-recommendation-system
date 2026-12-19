import type { ProfileOut } from '@/api/types'

export type Pair = { you: ProfileOut; match: ProfileOut; youName: string; matchName: string }

/** 118 → "118 BPM"; a unitless trait stays a bare number. */
export const withUnit = (value: number, unit: string) => (unit ? `${value} ${unit}` : String(value))

/** Pitch classes in the order the analysis stores them (C to B). */
export const NOTES = ['C', 'C♯', 'D', 'D♯', 'E', 'F', 'F♯', 'G', 'G♯', 'A', 'A♯', 'B'] as const

export const DASH = '—'
