import type { Family } from './families'

/**
 * The site's three palettes (user's pick, 2026-12-19): Sanzo Wada's olive buff, pinkish
 * cinnamon and blue violet, each taking a turn as the main colour, as in the prototype
 * (`.superpowers/brainstorm/hero-ref`). The roles are the prototype's CSS variables,
 * written as solid colours. Where a prototype value failed a gate in `palettes.test.ts`,
 * only its lightness moved (OKLCH), so every colour keeps a source hue.
 */
export type ThemeName = 'olive' | 'cinnamon' | 'violet'

export type Theme = {
  name: ThemeName
  label: string
  source: string[] // the three Wada colours, this theme's main colour first
  sourceNames: string[]
  dark: boolean // a dark page: the browser's own controls follow it
  bgPage: string
  ink: string // text
  inkMuted: string // secondary text
  primary: string // the main colour
  secondary: string
  tertiary: string
  boxBg: string // buttons, card faces, the search bar
  boxInk: string
  boxBorder: string
  sleeveFrame: string // the card sleeve's frame
  sleevePaper: string // paper surfaces: sleeves, the comparison sheet
  sleeveInk: string
  sleeveMuted: string
  families: Record<Family, string> // map dots by genre family
  other: string // map dots of songs in no family
  chartYou: string // charts on paper: your song
  chartMatch: string // charts on paper: the match
}

const OLIVE = '#a5a792'
const CINNAMON = '#c19c74'
const VIOLET = '#3d2f8b'
const NAMES: Record<string, string> = { [OLIVE]: 'Olive buff', [CINNAMON]: 'Pinkish cinnamon', [VIOLET]: 'Blue violet' }
const sources = (...hex: string[]) => ({ source: hex, sourceNames: hex.map((h) => NAMES[h]) })

// Shared by the two light pages: dark steps of the three hues, two per hue
const LIGHT_FAMILIES: Record<Family, string> = {
  pop: '#6159b9',
  rock: '#382985',
  hiphop: '#84613b',
  country: '#55350c',
  jazz: '#6a6d43',
  reggae: '#3e4018',
}
// Checked with the dataviz validator on paper #faf9f5: colour-blind ΔE 26.6, contrast ≥ 3
const CHART = { chartYou: '#a46d26', chartMatch: '#5546b0' }

export const THEMES: Record<ThemeName, Theme> = {
  olive: {
    name: 'olive',
    label: 'Olive',
    ...sources(OLIVE, CINNAMON, VIOLET),
    dark: false,
    bgPage: '#efefe9',
    ink: VIOLET,
    inkMuted: '#5d5c95', // prototype: violet at 70% on the page
    primary: OLIVE,
    secondary: CINNAMON,
    tertiary: VIOLET,
    boxBg: OLIVE,
    boxInk: '#392a86', // prototype #3d2f8b reached only 4.32:1 on olive buff
    boxBorder: VIOLET,
    sleeveFrame: CINNAMON,
    sleevePaper: '#faf9f5',
    sleeveInk: '#221859',
    sleeveMuted: '#4b3e8a',
    families: LIGHT_FAMILIES,
    other: '#77756c',
    ...CHART,
  },
  cinnamon: {
    name: 'cinnamon',
    label: 'Cinnamon',
    ...sources(CINNAMON, VIOLET, OLIVE),
    dark: false,
    bgPage: '#f4eae0',
    ink: VIOLET,
    inkMuted: '#5d5c95', // prototype: violet at 74% on the page
    primary: CINNAMON,
    secondary: VIOLET,
    tertiary: OLIVE,
    boxBg: CINNAMON,
    boxInk: '#24195c',
    boxBorder: VIOLET,
    sleeveFrame: OLIVE,
    sleevePaper: '#fcf8f2',
    sleeveInk: '#221859',
    sleeveMuted: '#4a3d85',
    families: LIGHT_FAMILIES,
    other: '#77756c',
    ...CHART,
  },
  violet: {
    name: 'violet',
    label: 'Violet',
    ...sources(VIOLET, OLIVE, CINNAMON),
    dark: true,
    bgPage: '#231a52',
    ink: '#f5f4ef',
    inkMuted: '#bebbc6', // prototype: paper at 74% on the page
    primary: VIOLET,
    secondary: OLIVE,
    tertiary: CINNAMON,
    boxBg: VIOLET,
    boxInk: '#f5f4ef',
    boxBorder: CINNAMON,
    sleeveFrame: CINNAMON,
    sleevePaper: '#f8f6f0',
    sleeveInk: '#1f1552',
    sleeveMuted: '#463980',
    families: {
      pop: '#9a96fc',
      rock: '#d2d3ff',
      hiphop: '#c29d75',
      country: '#f7d0a6',
      jazz: '#a5a97d',
      reggae: '#d8dcaf',
    },
    other: '#9596ae',
    ...CHART,
  },
}

export const DEFAULT_THEME: ThemeName = 'violet' // the user's pick for the site (2026-12-19)

export function isThemeName(value: string | null): value is ThemeName {
  return value !== null && Object.hasOwn(THEMES, value) // not `in`: that also matches "constructor"
}
