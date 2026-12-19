import { fireEvent, render, screen, within } from '@testing-library/react'
import { audioFile } from '@/test/files'
import { ACCEPT_ALL, FORMATS } from './formats'
import { UploadButton } from './UploadButton'

function setup(busy = false) {
  const onFile = vi.fn()
  const onRefused = vi.fn()
  const click = vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {})
  const view = render(
    <>
      <UploadButton onFile={onFile} onRefused={onRefused} busy={busy} />
      <button type="button">Elsewhere</button>
    </>,
  )
  const input = document.querySelector<HTMLInputElement>('input[type="file"]')!
  return { onFile, onRefused, click, input, view }
}
const arrow = () => screen.getByRole('button', { name: 'Choose a format' })
const FLAC = FORMATS.find((f) => f.id === 'flac')!

test('the main part opens the file picker for every format', () => {
  const { click, input } = setup()
  fireEvent.click(screen.getByRole('button', { name: 'Upload a song' }))
  expect(click).toHaveBeenCalledTimes(1)
  expect(input.accept).toBe(ACCEPT_ALL)
})

test('the arrow opens a menu of the five formats with the size note', () => {
  setup()
  expect(arrow()).toHaveAttribute('aria-haspopup', 'menu')
  expect(arrow()).toHaveAttribute('aria-expanded', 'false')
  fireEvent.click(arrow())
  expect(arrow()).toHaveAttribute('aria-expanded', 'true')
  const menu = screen.getByRole('menu', { name: 'Upload formats' })
  expect(within(menu).getAllByRole('menuitem').map((i) => i.textContent)).toEqual(FORMATS.map((f) => f.label))
  expect(menu).toHaveAccessibleDescription('All up to 25 MB. A WAV longer than about 2 minutes is over the limit.')
  expect(within(menu).getAllByRole('menuitem')[0]).toHaveFocus()
})

test('arrow keys move through the menu, Enter picks, and the picker opens filtered to that format', () => {
  const { click, input } = setup()
  fireEvent.click(arrow())
  const items = screen.getAllByRole('menuitem')
  fireEvent.keyDown(items[0], { key: 'ArrowUp' }) // wraps to the last
  expect(items[4]).toHaveFocus()
  fireEvent.keyDown(items[4], { key: 'Home' })
  fireEvent.keyDown(items[0], { key: 'ArrowDown' })
  fireEvent.keyDown(items[1], { key: 'ArrowDown' })
  fireEvent.keyDown(items[2], { key: 'ArrowDown' })
  expect(items[3]).toHaveFocus()
  fireEvent.keyDown(items[3], { key: 'Enter' })
  expect(input.accept).toBe(FLAC.accept)
  expect(click).toHaveBeenCalledTimes(1)
  expect(screen.queryByRole('menu')).toBeNull()
  expect(arrow()).toHaveFocus()
})

test('Esc closes the menu and focus goes back to the arrow; a click elsewhere closes it too', () => {
  setup()
  fireEvent.click(arrow())
  fireEvent.keyDown(screen.getAllByRole('menuitem')[2], { key: 'Escape' })
  expect(screen.queryByRole('menu')).toBeNull()
  expect(arrow()).toHaveFocus()
  fireEvent.click(arrow())
  fireEvent.pointerDown(screen.getByRole('button', { name: 'Elsewhere' }))
  expect(screen.queryByRole('menu')).toBeNull()
})

test('picking the same format twice opens the picker twice', () => {
  const { click } = setup()
  for (let i = 0; i < 2; i++) {
    fireEvent.click(arrow())
    fireEvent.click(screen.getByRole('menuitem', { name: 'FLAC' }))
  }
  expect(click).toHaveBeenCalledTimes(2)
})

test('a chosen file goes to onFile, and the input is cleared so the same file can be chosen again', () => {
  const { onFile, onRefused, input } = setup()
  const file = audioFile('song.mp3')
  fireEvent.change(input, { target: { files: [file] } })
  expect(onFile).toHaveBeenCalledWith(file)
  expect(onRefused).not.toHaveBeenCalled()
  expect(input.value).toBe('')
})

test.each([
  [0, 'That file is empty.'],
  [25 * 1024 * 1024 + 1, 'That file is over 25 MB. Try a shorter clip or an MP3.'],
])('a %i-byte file is refused before sending', (bytes, message) => {
  const { onFile, onRefused, input } = setup()
  fireEvent.change(input, { target: { files: [audioFile('big.wav', bytes)] } })
  expect(onRefused).toHaveBeenCalledWith(message)
  expect(onFile).not.toHaveBeenCalled()
})

test('while busy both parts are disabled and the main one says so', () => {
  setup(true)
  expect(screen.getByRole('button', { name: 'Analysing…' })).toBeDisabled()
  expect(arrow()).toBeDisabled()
})
