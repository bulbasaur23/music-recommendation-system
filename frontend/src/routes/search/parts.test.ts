import { liner } from './parts'

const ALL = ['timbre', 'rhythm', 'harmony', 'dynamics', 'genre', 'clap']

test('final review: the row summary says "below zero" instead of a negative % next to a 0% bar', () => {
  const b = { timbre: 0.52, rhythm: 0.49, harmony: -0.24, dynamics: 0.92, genre: 0.47, clap: 0.28 }
  expect(liner(b, ALL)).toBe('Most alike in dynamics (92%), least in harmony (below zero).')
})

test('the row summary keeps real percentages at or above zero', () => {
  const b = { timbre: 0.52, rhythm: 0.49, harmony: 0.04, dynamics: 0.92, genre: 0.47, clap: 0.28 }
  expect(liner(b, ALL)).toBe('Most alike in dynamics (92%), least in harmony (4%).')
})
