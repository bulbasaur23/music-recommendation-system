import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { THEMES } from './palettes'
import { ThemeProvider } from './ThemeProvider'
import { ThemeSwitcher } from './ThemeSwitcher'
import { useTheme } from './useTheme'

function ShowTheme() {
  return <p>{useTheme().theme.name}</p>
}

afterEach(() => window.history.replaceState(null, '', '/'))

test('?theme= picks the theme and sets data-theme and the colour variables', () => {
  window.history.replaceState(null, '', '/?theme=hashita')
  render(
    <ThemeProvider>
      <ShowTheme />
    </ThemeProvider>,
  )
  expect(screen.getByText('hashita')).toBeInTheDocument()
  const root = document.documentElement
  expect(root.dataset.theme).toBe('hashita')
  expect(root.style.getPropertyValue('--theme-bg')).toBe(THEMES.hashita.bg)
  expect(root.style.getPropertyValue('--family-rock')).toBe(THEMES.hashita.families.rock)
})

test.each(['neon', 'constructor', '__proto__', 'toString'])(
  'an unknown theme name (%s) falls back to Hashita',
  (name) => {
    window.history.replaceState(null, '', `/?theme=${name}`)
    render(
      <ThemeProvider>
        <ShowTheme />
      </ThemeProvider>,
    )
    expect(screen.getByText('hashita')).toBeInTheDocument()
  },
)

test('the switcher changes theme and keeps it in the address', async () => {
  render(
    <ThemeProvider>
      <ThemeSwitcher />
      <ShowTheme />
    </ThemeProvider>,
  )
  await act(() => userEvent.click(screen.getByRole('radio', { name: 'Kikyō' })))
  expect(screen.getByText('kikyo')).toBeInTheDocument()
  expect(document.documentElement.dataset.theme).toBe('kikyo')
  expect(window.location.search).toBe('?theme=kikyo')
  expect(screen.getByRole('radio', { name: 'Kikyō' })).toBeChecked()
})
