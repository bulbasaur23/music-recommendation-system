import { type ReactNode, useLayoutEffect, useMemo, useState } from 'react'
import { DEFAULT_THEME, isThemeName, THEMES, type Theme, type ThemeName } from './palettes'
import { ThemeContext } from './useTheme'

function fromAddress(): ThemeName {
  const name = new URLSearchParams(window.location.search).get('theme')
  return isThemeName(name) ? name : DEFAULT_THEME
}

/** The theme's colours as CSS variables on <html>: index.css maps them onto the UI. */
function apply(theme: Theme) {
  const root = document.documentElement
  root.dataset.theme = theme.name
  const vars: Record<string, string> = {
    '--theme-bg': theme.bg,
    '--theme-surface': theme.surface,
    '--theme-text': theme.text,
    '--theme-muted': theme.muted,
    '--theme-accent': theme.accent,
    '--theme-on-accent': theme.onAccent,
    '--theme-secondary': theme.secondary,
    '--family-other': theme.other,
  }
  for (const [family, colour] of Object.entries(theme.families)) vars[`--family-${family}`] = colour
  for (const [name, value] of Object.entries(vars)) root.style.setProperty(name, value)
}

/** Picks the theme from `?theme=` (fuji, kikyo, hashita; default hashita) until the user
 *  chooses one of the three palettes for good. */
export function ThemeProvider({ children }: { children: ReactNode }) {
  const [name, setName] = useState<ThemeName>(fromAddress)
  const theme = THEMES[name]

  useLayoutEffect(() => apply(theme), [theme])

  const value = useMemo(
    () => ({
      theme,
      setTheme(next: ThemeName) {
        const url = new URL(window.location.href)
        url.searchParams.set('theme', next)
        window.history.replaceState(window.history.state, '', url)
        setName(next)
      },
    }),
    [theme],
  )
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}
