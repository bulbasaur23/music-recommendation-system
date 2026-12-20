import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MatchStaff } from './MatchStaff'

const MATCHES = [
  { title: 'Give Me the Night', artist: 'George Benson', score: 0.41 },
  { title: 'Easy Lover', artist: 'Philip Bailey', score: 0.43 },
  { title: 'Pass The Dutchie', artist: 'Musical Youth', score: 0.38 },
]

test('one named, focusable note per match; the closest is filled', () => {
  render(<MatchStaff matches={MATCHES} label="Matches for Mr. Blue Sky" />)
  expect(screen.getByRole('group', { name: 'Matches for Mr. Blue Sky' })).toBeInTheDocument()
  const notes = screen.getAllByRole('button')
  expect(notes).toHaveLength(3)
  expect(notes[0]).toHaveAccessibleName('Closest match: Give Me the Night, George Benson, 41%')
  expect(notes[1]).toHaveAccessibleName('2nd closest: Easy Lover, Philip Bailey, 43%')
  expect(notes[0]).toHaveAttribute('data-closest', 'true')
  expect(notes[1]).not.toHaveAttribute('data-closest')
})

test('arrow keys move between notes; Enter and Space pick one', async () => {
  const picked: number[] = []
  render(<MatchStaff matches={MATCHES} label="Matches" onPick={(i) => picked.push(i)} />)
  const notes = screen.getAllByRole('button')
  await userEvent.tab()
  expect(notes[0]).toHaveFocus()
  await userEvent.keyboard('{ArrowRight}')
  expect(notes[1]).toHaveFocus()
  await userEvent.keyboard('{ArrowRight}{ArrowRight}')
  expect(notes[2]).toHaveFocus() // stops at the last note
  await userEvent.keyboard('{Enter}')
  await userEvent.keyboard('{ArrowLeft} ')
  expect(picked).toEqual([2, 1])
})

test('only one note is in the tab order', async () => {
  render(<MatchStaff matches={MATCHES} label="Matches" active={1} />)
  const notes = screen.getAllByRole('button')
  expect(notes.map((n) => n.getAttribute('tabindex'))).toEqual(['-1', '0', '-1'])
  expect(notes[1]).toHaveAttribute('aria-current', 'true')
})

test('clicking a note picks it', async () => {
  const picked: number[] = []
  render(<MatchStaff matches={MATCHES} label="Matches" onPick={(i) => picked.push(i)} />)
  await userEvent.click(screen.getAllByRole('button')[2])
  expect(picked).toEqual([2])
})

test('no matches, nothing drawn', () => {
  const { container } = render(<MatchStaff matches={[]} label="Matches" />)
  expect(container).toBeEmptyDOMElement()
})

// Review #2: what the note is must be visible, not only announced
test('focusing a note shows its rank, title, artist and score under the staff', async () => {
  render(<MatchStaff matches={MATCHES} label="Matches" />)
  await userEvent.tab()
  expect(screen.getByText('Closest match: Give Me the Night, George Benson, 41%', { selector: '.staff-caption' })).toBeInTheDocument()
  await userEvent.keyboard('{ArrowRight}')
  expect(screen.getByText('2nd closest: Easy Lover, Philip Bailey, 43%', { selector: '.staff-caption' })).toBeInTheDocument()
})

test('hovering a note shows it too', async () => {
  render(<MatchStaff matches={MATCHES} label="Matches" />)
  await userEvent.hover(screen.getAllByRole('button')[2])
  expect(screen.getByText('3rd closest: Pass The Dutchie, Musical Youth, 38%', { selector: '.staff-caption' })).toBeInTheDocument()
})

test('the tab stop follows focus; aria-current only when the page says which is current', async () => {
  const focused: number[] = []
  render(<MatchStaff matches={MATCHES} label="Matches" onFocusNote={(i) => focused.push(i)} />)
  const notes = screen.getAllByRole('button')
  expect(notes.some((n) => n.hasAttribute('aria-current'))).toBe(false)
  await userEvent.tab()
  await userEvent.keyboard('{ArrowRight}')
  expect(notes.map((n) => n.getAttribute('tabindex'))).toEqual(['-1', '0', '-1'])
  expect(focused).toEqual([0, 1])
})

test('note heads do not transition fill or stroke; staff lines are drawn at full strength (review #5, #7)', () => {
  const css = readFileSync(resolve(process.cwd(), 'src/styles/segue.css'), 'utf8')
  expect(css).not.toMatch(/\.staff-head \{[^}]*transition/)
  expect(css).not.toMatch(/\.staff-line \{[^}]*opacity/)
})
