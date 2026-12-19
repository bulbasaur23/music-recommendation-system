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
