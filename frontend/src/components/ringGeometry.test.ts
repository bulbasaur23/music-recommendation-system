import { FIFTHS, ringBars } from './ringGeometry'

test('the circle of fifths, starting at C', () => {
  expect(FIFTHS).toEqual([0, 7, 2, 9, 4, 11, 6, 1, 8, 3, 10, 5])
})

test('bars go round the circle of fifths: C at 0°, G at 30°, D at 60° … F at 330°', () => {
  const chroma = [1, 0.1, 0.5, 0.1, 0.6, 0.3, 0.2, 0.8, 0.1, 0.4, 0.1, 0.5]
  const bars = ringBars(chroma, 1)
  expect(bars.map((b) => b.note)).toEqual(['C', 'G', 'D', 'A', 'E', 'B', 'F♯', 'C♯', 'G♯', 'D♯', 'A♯', 'F'])
  expect(bars.map((b) => b.angle)).toEqual([0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330])
  expect(bars[1].length).toBeCloseTo(0.8) // G
})

test('lengths are shares of the pair’s peak, so both songs share one scale', () => {
  const bars = ringBars([0.5, 0, 0, 0, 0, 0, 0, 0.25, 0, 0, 0, 0], 2)
  expect(bars[0].length).toBeCloseTo(0.25)
  expect(bars[1].length).toBeCloseTo(0.125)
})

test('a zero or missing peak gives zero lengths, never NaN', () => {
  expect(ringBars(Array(12).fill(0), 0).every((b) => b.length === 0)).toBe(true)
})

test('with a floor, lengths stretch from the floor (drawn at 0.08) up to the peak', () => {
  const bars = ringBars([0.5, 0, 0.8, 0, 0, 0, 0, 1, 0, 0, 0, 0.6], 1, 0.5)
  expect(bars[0].length).toBeCloseTo(0.08) // C at the floor
  expect(bars[1].length).toBeCloseTo(1) // G at the peak
  expect(bars[2].length).toBeCloseTo(0.08 + 0.92 * 0.6) // D: 0.8 is 60% of the way up
  expect(bars[5].length).toBeCloseTo(0.08 + 0.92 * 0.2) // B (pitch class 11, 6th round the ring)
})
