import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

// Stage 6 (design refresh): three families as tokens, no text under 14 px, no uppercase labels.
const segue = readFileSync(resolve(__dirname, 'segue.css'), 'utf8')
const index = readFileSync(resolve(__dirname, '../index.css'), 'utf8')
const values = (css: string, prop: string) => [...css.matchAll(new RegExp(`(?<![-\\w])${prop}:\\s*([^;}]+)`, 'g'))].map((m) => m[1].trim())

test('no Belleza or Caveat anywhere', () => {
  for (const css of [segue, index]) {
    expect(css).not.toMatch(/Belleza/i)
    expect(css).not.toMatch(/Caveat/i)
  }
})

test('every font-size in segue.css is a size token or inherit', () => {
  const bad = values(segue, 'font-size').filter((v) => !/^(var\(--fs-[a-z0-9-]+\)|inherit)$/.test(v))
  expect(bad).toEqual([])
})

test('no uppercase labels', () => {
  expect(segue.match(/text-transform:\s*uppercase/g) ?? []).toEqual([])
})

test('font families come from the three tokens', () => {
  const bad = values(segue, 'font-family').filter((v) => !/^(var\(--font-(display|text|data)\)|inherit)$/.test(v))
  expect(bad).toEqual([])
})

test('the size tokens never resolve under 14px', () => {
  const tokens = [...index.matchAll(/(--fs-[a-z0-9-]+):\s*([^;]+);/g)]
  expect(tokens.length).toBeGreaterThanOrEqual(6)
  for (const [, name, v] of tokens) {
    const floor = /^(?:max|clamp)\(\s*(\d+(?:\.\d+)?)px/.exec(v.trim())
    expect(floor, `${name}: ${v}`).not.toBeNull()
    expect(Number(floor![1]), name).toBeGreaterThanOrEqual(14)
  }
})

test('the three family tokens name Playfair Display, Fraunces and Instrument Sans', () => {
  expect(index).toMatch(/--font-display:\s*'Playfair Display'/)
  expect(index).toMatch(/--font-text:\s*'Fraunces Variable'/)
  expect(index + segue).not.toMatch(/Cormorant/)
  expect(index).toMatch(/--font-data:\s*'Instrument Sans'/)
})
