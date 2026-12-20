import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { contrast, deltaE76, oklchHue } from './color'
import { familyOf } from './families'
import { DEFAULT_THEME, THEMES, type Theme } from './palettes'

const solid = (t: Theme) => [
  t.bgPage, t.ink, t.inkMuted, t.primary, t.secondary, t.tertiary, t.boxBg, t.boxInk, t.boxBorder,
  t.sleeveFrame, t.sleevePaper, t.sleeveInk, t.sleeveMuted, t.other, t.chartYou, t.chartMatch,
  ...Object.values(t.families),
]

test('there are three themes, main colour first', () => {
  expect(Object.keys(THEMES)).toEqual(['olive', 'cinnamon', 'violet'])
  expect(THEMES.olive.source[0]).toBe('#a5a792')
  expect(THEMES.cinnamon.source[0]).toBe('#c19c74')
  expect(THEMES.violet.source[0]).toBe('#3d2f8b')
  for (const t of Object.values(THEMES)) expect(t.source).toHaveLength(3)
})

test('Violet is the site default (user, 2026-12-19)', () => {
  expect(DEFAULT_THEME).toBe('violet')
})

describe.each(Object.values(THEMES))('theme $name', (t) => {
  test('every colour is a solid #rrggbb', () => {
    for (const c of solid(t)) expect(c).toMatch(/^#[0-9a-f]{6}$/)
  })

  test('text is readable', () => {
    expect(contrast(t.ink, t.bgPage)).toBeGreaterThanOrEqual(4.5)
    expect(contrast(t.inkMuted, t.bgPage)).toBeGreaterThanOrEqual(4.5)
    expect(contrast(t.boxInk, t.boxBg)).toBeGreaterThanOrEqual(4.5) // buttons, card faces
    expect(contrast(t.sleeveInk, t.sleevePaper)).toBeGreaterThanOrEqual(4.5)
    expect(contrast(t.sleeveMuted, t.sleevePaper)).toBeGreaterThanOrEqual(4.5)
  })

  test('map dots and chart marks stand out', () => {
    for (const c of [t.other, ...Object.values(t.families)]) expect(contrast(c, t.bgPage)).toBeGreaterThanOrEqual(3)
    for (const c of [t.chartYou, t.chartMatch]) expect(contrast(c, t.sleevePaper)).toBeGreaterThanOrEqual(3)
  })

  test('the six families are distinguishable', () => {
    const f = Object.values(t.families)
    expect(f).toHaveLength(6)
    for (let i = 0; i < f.length; i++)
      for (let j = i + 1; j < f.length; j++) expect(deltaE76(f[i], f[j])).toBeGreaterThanOrEqual(15)
  })

  test('every colour keeps one of the three source hues', () => {
    // The user's rule: lightness may move, hue never. Near-greys have no hue to keep.
    const sourceHues = t.source.map(oklchHue).filter((h): h is number => h !== null)
    for (const c of solid(t)) {
      const h = oklchHue(c)
      if (h === null) continue
      const drift = Math.min(...sourceHues.map((s) => Math.abs(((h - s + 540) % 360) - 180)))
      expect(drift, `${c} in ${t.name}`).toBeLessThanOrEqual(5)
    }
  })
})

test('literal colours in segue.css and the decor washes keep a source hue', () => {
  const css = readFileSync(resolve(process.cwd(), 'src/styles/segue.css'), 'utf8')
  const toHex = (r: number, g: number, b: number) => '#' + [r, g, b].map((v) => v.toString(16).padStart(2, '0')).join('')
  const found = [
    ...[...css.matchAll(/#([0-9a-fA-F]{6})\b/g)].map((m) => '#' + m[1].toLowerCase()),
    ...[...css.matchAll(/rgba?\((\d+),\s*(\d+),\s*(\d+)/g)].map((m) => toHex(+m[1], +m[2], +m[3])),
    ...Object.values(THEMES).flatMap((t) => Object.values(t.decor)).map((v) => {
      const m = v.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/)
      return m ? toHex(+m[1], +m[2], +m[3]) : v
    }),
  ]
  const sourceHues = THEMES.olive.source.map(oklchHue).filter((h): h is number => h !== null)
  expect(found.length).toBeGreaterThan(10)
  for (const c of new Set(found)) {
    const h = oklchHue(c)
    if (h === null) continue
    const drift = Math.min(...sourceHues.map((s) => Math.abs(((h - s + 540) % 360) - 180)))
    expect(drift, c).toBeLessThanOrEqual(8)
  }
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

test("index.css's first paint is the default theme's (no drift from palettes.ts)", () => {
  const css = readFileSync(resolve(process.cwd(), 'src/index.css'), 'utf8')
  const d = THEMES[DEFAULT_THEME]
  const expected: Record<string, string> = {
    'bg-page': d.bgPage, ink: d.ink, 'ink-muted': d.inkMuted, 'color-primary': d.primary,
    'color-secondary': d.secondary, 'color-tertiary': d.tertiary, 'primary-box-bg': d.boxBg,
    'primary-box-ink': d.boxInk,
  }
  for (const [name, value] of Object.entries(expected)) expect(css).toContain(`--${name}: ${value};`)
})

test("index.html paints the stored theme before the app loads (no fade from Violet), with palettes.ts's values", () => {
  const html = readFileSync(resolve(process.cwd(), 'index.html'), 'utf8')
  const json = html.match(/var paint = (\{[^\n]*\});/)
  expect(json, 'index.html needs `var paint = {...};` in its first-paint script').not.toBeNull()
  const paint = JSON.parse(json![1]) as Record<string, [string, string]>
  expect(paint).toEqual(Object.fromEntries(Object.values(THEMES).map((t) => [t.name, [t.bgPage, t.ink]])))
  expect(html.indexOf('var paint')).toBeLessThan(html.indexOf('src/main.tsx'))
})

test('the page colour only animates after the first theme is applied', () => {
  const css = readFileSync(resolve(process.cwd(), 'src/styles/segue.css'), 'utf8')
  const body = css.match(/\n    body \{[^}]*\}/)![0]
  expect(body).not.toMatch(/transition/)
  expect(css).toMatch(/\.theme-ready body \{[^}]*transition: background-color/)
})

test('the A/B swatch letters on the chart colours are large bold text and pass 3:1', () => {
  for (const t of Object.values(THEMES)) {
    expect(contrast(t.sleevePaper, t.chartYou), t.name).toBeGreaterThanOrEqual(3)
    expect(contrast(t.sleevePaper, t.chartMatch), t.name).toBeGreaterThanOrEqual(3)
  }
  const css = readFileSync(resolve(process.cwd(), 'src/styles/segue.css'), 'utf8')
  // WCAG "large": bold from 14 pt (18.66 px), at every root size
  expect(css).toMatch(/\.picked \.swatch \{[^}]*font-size: var\(--fs-lead\);[^}]*font-weight: 700/)
  const index = readFileSync(resolve(process.cwd(), 'src/index.css'), 'utf8')
  expect(index).toMatch(/--fs-lead: max\((19|[2-9]\d)px,/) // the token never drops under 19 px
})
