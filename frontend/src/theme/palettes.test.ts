import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { contrast, deltaE76, oklchHue } from './color'
import { familyOf } from './families'
import { THEMES, type Theme, DEFAULT_THEME } from './palettes'

const roles = (t: Theme) => [t.bg, t.surface, t.text, t.muted, t.accent, t.onAccent, t.secondary, t.other, ...Object.values(t.families)]

describe.each(Object.values(THEMES))('theme $name', (t) => {
  test('text is readable', () => {
    for (const fg of [t.text, t.muted]) {
      expect(contrast(fg, t.bg)).toBeGreaterThanOrEqual(4.5)
      expect(contrast(fg, t.surface)).toBeGreaterThanOrEqual(4.5)
    }
    expect(contrast(t.onAccent, t.accent)).toBeGreaterThanOrEqual(4.5) // button labels
  })

  test('accents and map dots stand out', () => {
    for (const c of [t.accent, t.secondary, t.other, ...Object.values(t.families)]) {
      expect(contrast(c, t.bg)).toBeGreaterThanOrEqual(3)
    }
  })

  test('the six families are distinguishable', () => {
    const f = Object.values(t.families)
    expect(f).toHaveLength(6)
    for (let i = 0; i < f.length; i++)
      for (let j = i + 1; j < f.length; j++) expect(deltaE76(f[i], f[j])).toBeGreaterThanOrEqual(15)
  })

  test('every colour keeps one of the four source hues', () => {
    // The user's rule: lightness may move, hue never. Near-greys have no hue to keep.
    const sourceHues = t.source.map(oklchHue).filter((h): h is number => h !== null)
    for (const c of roles(t)) {
      const h = oklchHue(c)
      if (h === null) continue
      const drift = Math.min(...sourceHues.map((s) => Math.abs(((h - s + 540) % 360) - 180)))
      expect(drift, `${c} in ${t.name}`).toBeLessThanOrEqual(5)
    }
  })
})

test('there are three themes, each built from four source colours', () => {
  expect(Object.keys(THEMES)).toEqual(['fuji', 'kikyo', 'hashita'])
  for (const t of Object.values(THEMES)) expect(t.source).toHaveLength(4)
})

test('contrast and deltaE76 match known values', () => {
  expect(contrast('#000000', '#ffffff')).toBeCloseTo(21, 5)
  expect(contrast('#777777', '#ffffff')).toBeCloseTo(4.48, 2)
  expect(deltaE76('#ff0000', '#ff0000')).toBe(0)
  expect(deltaE76('#000000', '#ffffff')).toBeCloseTo(100, 0)
  expect(oklchHue('#808080')).toBeNull()
})

test('familyOf maps iTunes genres', () => {
  expect(familyOf('Hard Rock')).toBe('rock')
  expect(familyOf('Soca')).toBe('reggae')
  expect(familyOf('Hip-Hop/Rap')).toBe('hiphop')
  expect(familyOf('Singer/Songwriter')).toBe('country')
  expect(familyOf('Christmas: R&B')).toBe('hiphop')
  expect(familyOf('Musicals')).toBe('jazz')
  expect(familyOf('Pop')).toBe('pop')
  expect(familyOf('Anime')).toBeNull()
  expect(familyOf(null)).toBeNull()
})

test('Hashita is the site theme (user, 2026-12-17)', () => {
  expect(DEFAULT_THEME).toBe('hashita')
})

test("index.css's first-paint colours are the default theme's (no drift from palettes.ts)", () => {
  const css = readFileSync(resolve(process.cwd(), 'src/index.css'), 'utf8')
  const d = THEMES[DEFAULT_THEME]
  const expected: Record<string, string> = {
    bg: d.bg, surface: d.surface, text: d.text, muted: d.muted,
    accent: d.accent, 'on-accent': d.onAccent, secondary: d.secondary,
  }
  for (const [name, value] of Object.entries(expected)) expect(css).toContain(`--theme-${name}: ${value};`)
})
