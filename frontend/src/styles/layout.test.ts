import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const segue = readFileSync(resolve(__dirname, 'segue.css'), 'utf8')

/** Every rule whose selector names the class, media queries included. */
const rulesFor = (name: string) => [...segue.matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter((m) => new RegExp(`\\.${name}(?![-\\w])`).test(m[1])).map((m) => m[2])

// The heading, the notes, the staff and the rows share one left edge. The heading was once
// pushed in to sit above the rows' cards, past numbers the rows no longer show.
test.each(['recommendations-header', 'empty-results'])('%s starts at the left edge of the list', (name) => {
  const rules = rulesFor(name)
  expect(rules.length).toBeGreaterThan(0)
  for (const rule of rules) {
    expect(rule).not.toMatch(/padding-left|margin-left/)
    const padding = /(?<![-\w])padding:\s*([^;]+)/.exec(rule)?.[1].trim().split(/\s+/)
    if (padding) expect(padding[3] ?? padding[1] ?? padding[0]).toBe('0')
  }
})
