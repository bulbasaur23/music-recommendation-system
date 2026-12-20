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
  const group = screen.getByRole('group', { name: 'What should sound alike?' })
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


// Stage 7: "What should sound alike?" with presets
const radios = () => screen.getAllByRole('radio')

test('a radio group of four presets; the one matching the parts switched on is checked', () => {
  render(<Harness seen={[]} start={['rhythm', 'dynamics']} />)
  const group = screen.getByRole('radiogroup', { name: 'Presets' })
  expect(group).toBeInTheDocument()
  expect(radios().map((r) => r.textContent)).toEqual(['Same vibe', 'Same groove', 'Same harmony', 'Everything'])
  expect(screen.getByRole('radio', { name: 'Same groove' })).toBeChecked()
  expect(radios().filter((r) => r.getAttribute('aria-checked') === 'true')).toHaveLength(1)
})

test('parts that match no preset: no preset checked, and the first one is the tab stop', () => {
  render(<Harness seen={[]} start={['rhythm']} />)
  expect(radios().filter((r) => r.getAttribute('aria-checked') === 'true')).toHaveLength(0)
  expect(radios().map((r) => r.getAttribute('tabindex'))).toEqual(['0', '-1', '-1', '-1'])
})

test('choosing a preset switches on exactly its parts', () => {
  const seen: string[][] = []
  render(<Harness seen={seen} />)
  fireEvent.click(screen.getByRole('radio', { name: 'Same groove' }))
  expect(seen.at(-1)).toEqual(['rhythm', 'dynamics'])
  expect(screen.getByRole('button', { name: 'Rhythm' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('button', { name: 'Timbre' })).toHaveAttribute('aria-pressed', 'false')
})

test('arrow keys move along the presets and choose them; focus follows', () => {
  const seen: string[][] = []
  render(<Harness seen={seen} />) // all six: Everything is checked
  const all = screen.getByRole('radio', { name: 'Everything' })
  all.focus()
  fireEvent.keyDown(all, { key: 'ArrowRight' }) // wraps to the first
  expect(seen.at(-1)).toEqual(['genre', 'clap'])
  expect(screen.getByRole('radio', { name: 'Same vibe' })).toHaveFocus()
  fireEvent.keyDown(screen.getByRole('radio', { name: 'Same vibe' }), { key: 'ArrowLeft' })
  expect(seen.at(-1)).toEqual(['timbre', 'rhythm', 'harmony', 'dynamics', 'genre', 'clap'])
  expect(all).toHaveFocus()
})

test('switching one part so the set matches no preset unchecks the preset', () => {
  render(<Harness seen={[]} start={['genre', 'clap']} />)
  expect(screen.getByRole('radio', { name: 'Same vibe' })).toBeChecked()
  fireEvent.click(screen.getByRole('button', { name: 'Rhythm' }))
  expect(radios().filter((r) => r.getAttribute('aria-checked') === 'true')).toHaveLength(0)
})


test('each part card is the switch itself: one button per card, no box inside it (user, stage 7)', () => {
  const { container } = render(<Harness seen={[]} />)
  const cards = container.querySelectorAll('.part-card')
  expect(cards).toHaveLength(6)
  for (const card of Array.from(cards)) {
    expect(card.tagName).toBe('BUTTON')
    expect(card.querySelectorAll('button')).toHaveLength(0)
  }
  const timbre = screen.getByRole('button', { name: 'Timbre' })
  expect(timbre).toHaveClass('part-card')
  expect(timbre).toHaveAttribute('aria-pressed', 'true')
})
