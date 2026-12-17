import type { Family } from './families'

/**
 * The user's three palettes (2026-12-17), each four colours from a colour-dictionary
 * page, sampled from the scans. Every other colour keeps one of those four hues
 * (OKLCH) and moves only its lightness, so text and map dots pass contrast on screens;
 * printed colours are duller than screen ones. `palettes.test.ts` enforces the gates.
 * Where a source colour works as-is in its role, it is used unchanged.
 */
export type ThemeName = 'fuji' | 'kikyo' | 'hashita'

export type Theme = {
  name: ThemeName
  label: string
  source: string[] // the four sampled colours, in the scan's order
  sourceNames: string[]
  bg: string // page
  surface: string // panels, inputs
  text: string
  muted: string // secondary text
  accent: string // "your song", primary buttons
  onAccent: string // text on accent
  secondary: string // second accent: links, the closest-match line
  families: Record<Family, string> // map dots by genre family
  other: string // map dots of songs in no family
}

export const THEMES: Record<ThemeName, Theme> = {
  fuji: {
    name: 'fuji',
    label: 'Fuji',
    source: ['#a59dc5', '#a26f14', '#bc657c', '#532937'],
    sourceNames: ['Grayish lavender', 'Khaki', 'Eosine pink', 'Dark slate purple'],
    bg: '#1c080f',
    surface: '#532937', // dark slate purple, as printed
    text: '#e8e6f5',
    muted: '#b2aec1',
    accent: '#a26f14', // khaki, as printed
    onAccent: '#100205',
    secondary: '#bc657c', // eosine pink, as printed
    families: {
      pop: '#fd9db5',
      rock: '#c67690',
      hiphop: '#8e83b6',
      country: '#c89342',
      jazz: '#d2cbf1',
      reggae: '#fed7a1',
    },
    other: '#727079',
  },
  kikyo: {
    name: 'kikyo',
    label: 'Kikyō',
    source: ['#4b318c', '#973b7b', '#892a18', '#b61917'],
    sourceNames: ['Blue violet', 'Eupatorium purple', 'Brick red', 'Spectrum red'],
    bg: '#10022b',
    surface: '#4b318c', // blue violet, as printed
    text: '#ebe8ff',
    muted: '#b7b1da',
    accent: '#f75e51',
    onAccent: '#10022b',
    secondary: '#e07ebf',
    families: {
      pop: '#fc97d9',
      rock: '#e95145',
      hiphop: '#9480e2',
      country: '#fa9a86',
      jazz: '#cbc1ff',
      reggae: '#c96450',
    },
    other: '#716f81',
  },
  hashita: {
    name: 'hashita',
    label: 'Hashita',
    source: ['#8b5499', '#d0a85f', '#151419', '#1e2a73'],
    sourceNames: ['Aconite violet', 'Cinnamon buff', 'Black', 'Deep Lyons blue'],
    bg: '#151419', // black, as printed
    surface: '#1e2a73', // deep Lyons blue, as printed
    text: '#f8e9d1',
    muted: '#c2b6a2',
    accent: '#d0a85f', // cinnamon buff, as printed
    onAccent: '#151419',
    secondary: '#8b5499', // aconite violet, as printed
    families: {
      pop: '#edcc93',
      rock: '#b58a36',
      hiphop: '#b576c5',
      country: '#dcb3e7',
      jazz: '#8199ed',
      reggae: '#c0d0fe',
    },
    other: '#86858c',
  },
}

export const DEFAULT_THEME: ThemeName = 'hashita' // the user's pick for the site (2026-12-17)

export function isThemeName(value: string | null): value is ThemeName {
  return value !== null && Object.hasOwn(THEMES, value) // not `in`: that also matches "constructor"
}
