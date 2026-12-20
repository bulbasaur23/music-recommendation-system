import { notePositions, staffLines } from './staff'

const W = 600
const H = 160

test('notes step left to right by rank with equal gaps inside the width', () => {
  const ps = notePositions([0.7, 0.6, 0.55, 0.5, 0.48, 0.45, 0.4, 0.38, 0.3, 0.2], W, H)
  expect(ps).toHaveLength(10)
  const gaps = ps.slice(1).map((p, i) => p.x - ps[i].x)
  for (const g of gaps) expect(g).toBeCloseTo(gaps[0], 6)
  expect(gaps[0]).toBeGreaterThan(0)
  expect(ps[0].x).toBeGreaterThan(0)
  expect(ps[9].x).toBeLessThan(W)
})

test('score 1 sits on the top line, 0 on the bottom line, below zero stays on the bottom line', () => {
  const [top, , , , bottom] = staffLines(H)
  const [a, b, c] = notePositions([1, 0, -0.2], W, H)
  expect(a.y).toBeCloseTo(top, 6)
  expect(b.y).toBeCloseTo(bottom, 6)
  expect(c.y).toBeCloseTo(bottom, 6)
})

test('a higher score sits higher on the staff', () => {
  const [a, b] = notePositions([0.6, 0.3], W, H)
  expect(a.y).toBeLessThan(b.y)
})

test('five evenly spaced staff lines', () => {
  const ys = staffLines(H)
  expect(ys).toHaveLength(5)
  const gaps = ys.slice(1).map((y, i) => y - ys[i])
  for (const g of gaps) expect(g).toBeCloseTo(gaps[0], 6)
})

test('no scores, no notes', () => {
  expect(notePositions([], W, H)).toEqual([])
})
