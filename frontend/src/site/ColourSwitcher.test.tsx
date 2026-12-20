import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { act, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { renderWithProviders } from '@/test/render'
import { ColourSwitcher } from './ColourSwitcher'

afterEach(() => {
  window.history.replaceState(null, '', '/')
  localStorage.clear()
})

test('three palette buttons; the current one is pressed', () => {
  renderWithProviders(<ColourSwitcher />)
  const group = screen.getByRole('group', { name: 'Main colour' })
  expect(group).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Violet' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('button', { name: 'Olive' })).toHaveAttribute('aria-pressed', 'false')
})

test('clicking a palette switches the theme', async () => {
  renderWithProviders(<ColourSwitcher />)
  await act(() => userEvent.click(screen.getByRole('button', { name: 'Olive' })))
  expect(document.documentElement.dataset.theme).toBe('olive')
  expect(screen.getByRole('button', { name: 'Olive' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('button', { name: 'Cinnamon' })).toHaveAttribute('aria-pressed', 'false')
  expect(screen.getByRole('button', { name: 'Violet' })).toHaveAttribute('aria-pressed', 'false')
})

test('on touch screens every colour button is at least 44 px to tap (stage 6)', () => {
  const css = readFileSync(resolve(process.cwd(), 'src/styles/segue.css'), 'utf8')
  const coarse = [...css.matchAll(/@media \(pointer: coarse\) \{([\s\S]*?)\n\s*\}\n/g)].map((m) => m[1]).join('\n')
  expect(coarse).toMatch(/\.color-choice-btn \{[^}]*min-height: 44px/)
  expect(coarse).toMatch(/\.color-choice-btn \{[^}]*min-width: 44px/)
})

test('a .paper reading surface uses the theme paper and ink (stage 6)', () => {
  const css = readFileSync(resolve(process.cwd(), 'src/styles/segue.css'), 'utf8')
  expect(css).toMatch(/\.paper \{[^}]*background: var\(--sleeve-paper-bg\)[^}]*color: var\(--sleeve-ink\)/)
})
