import { render, screen, within } from '@testing-library/react'
import { profileOut } from '@/test/fixtures'
import { PitchRing } from './PitchRing'

const YOU = profileOut({ key: 'F major', chroma: [0.4, 0.1, 0.5, 0.1, 0.6, 0.9, 0.2, 0.3, 0.1, 0.7, 0.2, 0.3] })
const MATCH = profileOut({ key: 'C major', chroma: [0.9, 0.1, 0.5, 0.1, 0.6, 0.3, 0.2, 0.8, 0.1, 0.4, 0.1, 0.5] })

test('one image named after both keys, with both songs drawn', () => {
  const { container } = render(<PitchRing you={YOU} match={MATCH} youName="Mr. Blue Sky" matchName="Golden Slumbers" />)
  expect(screen.getByRole('img', { name: 'Pitch profiles around the circle of fifths: Mr. Blue Sky in F major, Golden Slumbers in C major' })).toBeInTheDocument()
  expect(container.querySelectorAll('.ring-bar-you')).toHaveLength(12)
  expect(container.querySelectorAll('.ring-bar-match')).toHaveLength(12)
})

test('a table gives every note with both values, in circle-of-fifths order', () => {
  render(<PitchRing you={YOU} match={MATCH} youName="Mr. Blue Sky" matchName="Golden Slumbers" />)
  const table = screen.getByRole('table', { name: /Pitch profile/ })
  const rows = within(table).getAllByRole('row').slice(1)
  expect(rows).toHaveLength(12)
  expect(rows[0]).toHaveTextContent(/^C44%100%$/) // C: 0.4 and 0.9 of the pair's peak 0.9
  expect(within(table).getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['Note', 'Mr. Blue Sky', 'Golden Slumbers'])
})

test('a caption names both keys', () => {
  render(<PitchRing you={YOU} match={MATCH} youName="Mr. Blue Sky" matchName="Golden Slumbers" />)
  expect(screen.getByText('Mr. Blue Sky is in F major, Golden Slumbers in C major.')).toBeInTheDocument()
})

test('another match: the match bars take its lengths', () => {
  const { container, rerender } = render(<PitchRing you={YOU} match={MATCH} youName="A" matchName="B" />)
  const before = container.querySelector<SVGElement>('.ring-bar-match')!.style.getPropertyValue('--len')
  rerender(<PitchRing you={YOU} match={profileOut({ chroma: [0.1, 0.1, 0.5, 0.1, 0.6, 0.3, 0.2, 0.8, 0.1, 0.4, 0.1, 0.5] })} youName="A" matchName="C" />)
  expect(container.querySelector<SVGElement>('.ring-bar-match')!.style.getPropertyValue('--len')).not.toBe(before)
})

test('no pitch profile: a sentence instead of a ring', () => {
  const { container } = render(<PitchRing you={profileOut({ chroma: [] })} match={MATCH} youName="A" matchName="B" />)
  expect(screen.queryByRole('img')).toBeNull()
  expect(container).toHaveTextContent('No pitch profile was measured for this pair.')
})

test("the ring stretches between the pair's quietest and strongest note; the table keeps shares of the strongest", () => {
  const { container } = render(<PitchRing you={YOU} match={MATCH} youName="Mr. Blue Sky" matchName="Golden Slumbers" />)
  const lens = (cls: string) => Array.from(container.querySelectorAll<SVGElement>(cls)).map((b) => Number(b.style.getPropertyValue('--len')))
  const all = [...lens('.ring-bar-you'), ...lens('.ring-bar-match')]
  expect(Math.min(...all)).toBeCloseTo(0.08)
  expect(Math.max(...all)).toBeCloseTo(1)
  expect(screen.getByText(/Bars run from the quietest note of the two songs to the strongest/)).toBeInTheDocument()
  const rows = within(screen.getByRole('table', { name: /Pitch profile/ })).getAllByRole('row').slice(1)
  expect(rows[0]).toHaveTextContent(/^C44%100%$/)
})
