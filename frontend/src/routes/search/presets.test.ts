import { PRESETS, presetOf } from './presets'

test('four presets with their parts, in the API order', () => {
  expect(PRESETS.map((p) => [p.id, p.label, p.parts])).toEqual([
    ['vibe', 'Same vibe', ['genre', 'clap']],
    ['groove', 'Same groove', ['rhythm', 'dynamics']],
    ['harmony', 'Same harmony', ['timbre', 'harmony']],
    ['all', 'Everything', ['timbre', 'rhythm', 'harmony', 'dynamics', 'genre', 'clap']],
  ])
})

test('presetOf matches exactly, in any order, and is null otherwise', () => {
  expect(presetOf(['clap', 'genre'])).toBe('vibe')
  expect(presetOf(['dynamics', 'rhythm'])).toBe('groove')
  expect(presetOf(['harmony', 'timbre'])).toBe('harmony')
  expect(presetOf(['timbre', 'rhythm', 'harmony', 'dynamics', 'genre', 'clap'])).toBe('all')
  expect(presetOf(['rhythm'])).toBeNull()
  expect(presetOf(['rhythm', 'dynamics', 'genre'])).toBeNull()
  expect(presetOf([])).toBeNull()
})
