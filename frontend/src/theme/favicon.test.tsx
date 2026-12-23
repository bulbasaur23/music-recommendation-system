import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { act, render } from '@testing-library/react'
import { afterEach, beforeEach, expect, test } from 'vitest'
import { faviconSvg } from './favicon'
import { DEFAULT_THEME, THEMES, type ThemeName } from './palettes'
import { ThemeProvider } from './ThemeProvider'
import { useTheme } from './useTheme'

const icon = () => document.querySelector<HTMLLinkElement>('link[rel="icon"]')!
const shown = () => decodeURIComponent(icon().getAttribute('href')!)

beforeEach(() => {
  window.localStorage.clear()
  window.history.replaceState(null, '', '/')
  document.head.insertAdjacentHTML('beforeend', '<link rel="icon" type="image/svg+xml" href="/favicon.svg">')
})
afterEach(() => icon().remove())

test("the file served before the app loads is the default palette's icon", () => {
  const file = readFileSync(resolve('public/favicon.svg'), 'utf8').trim()
  expect(file).toBe(faviconSvg(THEMES[DEFAULT_THEME]))
})

test('the tab icon wears the chosen palette and follows a switch', () => {
  let pick!: (name: ThemeName) => void
  function Probe() {
    pick = useTheme().setTheme
    return null
  }
  render(
    <ThemeProvider>
      <Probe />
    </ThemeProvider>,
  )
  for (const theme of Object.values(THEMES)) {
    act(() => pick(theme.name))
    expect(shown()).toContain(faviconSvg(theme))
    expect(shown()).toContain(theme.boxBg)
    expect(shown()).toContain(theme.boxInk)
  }
})
