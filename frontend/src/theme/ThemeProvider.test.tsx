import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { THEMES } from './palettes'
import { STORAGE_KEY, ThemeProvider } from './ThemeProvider'
import { useTheme } from './useTheme'

function ShowTheme() {
  const { theme, setTheme } = useTheme()
  return (
    <>
      <p>{theme.name}</p>
      <button type="button" onClick={() => setTheme('cinnamon')}>cinnamon please</button>
    </>
  )
}
const renderTheme = () =>
  render(
    <ThemeProvider>
      <ShowTheme />
    </ThemeProvider>,
  )

afterEach(() => {
  window.history.replaceState(null, '', '/')
  localStorage.clear()
})

test('?theme= picks the theme and sets data-theme and the colour variables', () => {
  window.history.replaceState(null, '', '/?theme=olive')
  renderTheme()
  expect(screen.getByText('olive')).toBeInTheDocument()
  const root = document.documentElement
  expect(root.dataset.theme).toBe('olive')
  expect(root.style.getPropertyValue('--bg-page')).toBe(THEMES.olive.bgPage)
  expect(root.style.getPropertyValue('--primary-box-bg')).toBe(THEMES.olive.boxBg)
  expect(root.style.getPropertyValue('--family-rock')).toBe(THEMES.olive.families.rock)
  expect(root.style.colorScheme).toBe('light')
})

test('with no choice anywhere the site is Violet, a dark page', () => {
  renderTheme()
  expect(screen.getByText('violet')).toBeInTheDocument()
  expect(document.documentElement.style.colorScheme).toBe('dark')
})

test('a chosen theme is kept for the next visit', async () => {
  const first = renderTheme()
  await act(() => userEvent.click(screen.getByRole('button', { name: 'cinnamon please' })))
  expect(localStorage.getItem(STORAGE_KEY)).toBe('cinnamon')
  expect(window.location.search).toBe('?theme=cinnamon')
  first.unmount()
  window.history.replaceState(null, '', '/')
  renderTheme()
  expect(screen.getByText('cinnamon')).toBeInTheDocument()
})

test('?theme= beats the stored choice', () => {
  localStorage.setItem(STORAGE_KEY, 'cinnamon')
  window.history.replaceState(null, '', '/?theme=olive')
  renderTheme()
  expect(screen.getByText('olive')).toBeInTheDocument()
})

test.each(['hashita', 'neon', 'constructor', '__proto__', 'toString'])(
  'an unknown stored or linked theme name (%s) falls back to Violet',
  (name) => {
    localStorage.setItem(STORAGE_KEY, name)
    window.history.replaceState(null, '', `/?theme=${name}`)
    renderTheme()
    expect(screen.getByText('violet')).toBeInTheDocument()
  },
)

test('marks <html> theme-ready after the first apply, so later changes animate', async () => {
  document.documentElement.classList.remove('theme-ready')
  render(
    <ThemeProvider>
      <p>x</p>
    </ThemeProvider>,
  )
  await waitFor(() => expect(document.documentElement).toHaveClass('theme-ready'))
})
