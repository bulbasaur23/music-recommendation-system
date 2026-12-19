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
