import { fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { partsFromParam, partsToParam } from './parts'
import { Switches } from './Switches'

function Harness({ start = ['timbre', 'rhythm', 'harmony', 'dynamics', 'genre', 'clap'], seen }: { start?: string[]; seen: string[][] }) {
  const [on, setOn] = useState(start)
  return (
    <Switches
      on={on}
      onChange={(next) => {
        seen.push(next)
        setOn(next)
      }}
    />
  )
}

test('six buttons, all pressed by default', () => {
  render(<Harness seen={[]} />)
  const group = screen.getByRole('group', { name: 'Parts that count' })
  const names = ['Timbre', 'Rhythm', 'Harmony', 'Dynamics', 'Genre', 'Overall sound']
  for (const name of names) expect(screen.getByRole('button', { name })).toHaveAttribute('aria-pressed', 'true')
  expect(group).toBeInTheDocument()
})

test('turning a part off reports the rest in the fixed order', () => {
  const seen: string[][] = []
  render(<Harness seen={seen} />)
  fireEvent.click(screen.getByRole('button', { name: 'Harmony' }))
  expect(seen).toEqual([['timbre', 'rhythm', 'dynamics', 'genre', 'clap']])
  expect(screen.getByRole('button', { name: 'Harmony' })).toHaveAttribute('aria-pressed', 'false')
  fireEvent.click(screen.getByRole('button', { name: 'Harmony' }))
  expect(seen[1]).toEqual(['timbre', 'rhythm', 'harmony', 'dynamics', 'genre', 'clap'])
})

test('the last part on stays on, with a message', () => {
  const seen: string[][] = []
  render(<Harness start={['genre']} seen={seen} />)
  fireEvent.click(screen.getByRole('button', { name: 'Genre' }))
  expect(seen).toEqual([])
  expect(screen.getByRole('button', { name: 'Genre' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByText('Keep at least one part on.')).toBeInTheDocument()
})

test('the address keeps the parts: absent means all six', () => {
  expect(partsFromParam(null)).toEqual(['timbre', 'rhythm', 'harmony', 'dynamics', 'genre', 'clap'])
  expect(partsFromParam('genre,rhythm')).toEqual(['rhythm', 'genre'])
  expect(partsFromParam('rhythm,bogus,,constructor')).toEqual(['rhythm'])
  expect(partsFromParam('bogus')).toEqual(['timbre', 'rhythm', 'harmony', 'dynamics', 'genre', 'clap'])
  expect(partsToParam(['timbre', 'rhythm', 'harmony', 'dynamics', 'genre', 'clap'])).toBeNull()
  expect(partsToParam(['rhythm', 'genre'])).toBe('rhythm,genre')
})

test('each switch says in plain words what it measures', () => {
  render(<Harness seen={[]} />)
  expect(screen.getByRole('button', { name: 'Timbre' })).toHaveAccessibleDescription('The colour of the sound: which instruments, how bright or rough.')
  expect(screen.getByRole('button', { name: 'Rhythm' })).toHaveAccessibleDescription('Tempo, and how strong and regular the beat is.')
  expect(screen.getByRole('button', { name: 'Harmony' })).toHaveAccessibleDescription('The notes and chords used, and the key.')
  expect(screen.getByRole('button', { name: 'Dynamics' })).toHaveAccessibleDescription('How loud, and how much the loudness changes.')
  expect(screen.getByRole('button', { name: 'Genre' })).toHaveAccessibleDescription("The CLAP model's guess at the style.")
  expect(screen.getByRole('button', { name: 'Overall sound' })).toHaveAccessibleDescription("The CLAP model's sense of the whole recording.")
  expect(screen.getByText('Tempo, and how strong and regular the beat is.')).toBeVisible()
})
