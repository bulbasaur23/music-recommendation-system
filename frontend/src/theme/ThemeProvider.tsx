import { type ReactNode, useEffect, useLayoutEffect, useMemo, useState } from 'react'
import { applyFavicon } from './favicon'
import { DEFAULT_THEME, isThemeName, THEMES, type Theme, type ThemeName } from './palettes'
import { ThemeContext } from './useTheme'

export const STORAGE_KEY = 'segue-theme'

function stored(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY)
  } catch {
    return null // storage blocked (private mode, sandboxed frame)
  }
}

/** `?theme=` first (shareable), then the visitor's last choice, then the site default. */
function initialTheme(): ThemeName {
  const linked = new URLSearchParams(window.location.search).get('theme')
  if (isThemeName(linked)) return linked
  const kept = stored()
  return isThemeName(kept) ? kept : DEFAULT_THEME
}

/** The theme as CSS variables on <html>, named as in the prototype; segue.css and
 *  index.css read them. */
function apply(theme: Theme) {
  const root = document.documentElement
  root.dataset.theme = theme.name
  root.style.colorScheme = theme.dark ? 'dark' : 'light'
  const vars: Record<string, string> = {
    '--bg-page': theme.bgPage,
    '--ink': theme.ink,
    '--ink-muted': theme.inkMuted,
    '--color-primary': theme.primary,
    '--color-secondary': theme.secondary,
    '--color-tertiary': theme.tertiary,
    '--primary-box-bg': theme.boxBg,
    '--primary-box-ink': theme.boxInk,
    '--primary-box-border': theme.boxBorder,
    '--sleeve-frame-bg': theme.sleeveFrame,
    '--sleeve-paper-bg': theme.sleevePaper,
    '--sleeve-ink': theme.sleeveInk,
    '--sleeve-muted': theme.sleeveMuted,
    '--chart-you': theme.chartYou,
    '--chart-match': theme.chartMatch,
    '--family-other': theme.other,
  }
  for (const [family, colour] of Object.entries(theme.families)) vars[`--family-${family}`] = colour
  for (const [name, value] of Object.entries(theme.decor)) vars[`--${name}`] = value
  for (const [name, value] of Object.entries(vars)) root.style.setProperty(name, value)
  applyFavicon(theme)
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [name, setName] = useState<ThemeName>(initialTheme)
  const theme = THEMES[name]

  useLayoutEffect(() => apply(theme), [theme])
  useEffect(() => {
    // After the first paint in the right theme: from now on, theme changes may animate
    const id = requestAnimationFrame(() => document.documentElement.classList.add('theme-ready'))
    return () => cancelAnimationFrame(id)
  }, [])

  const value = useMemo(
    () => ({
      theme,
      setTheme(next: ThemeName) {
        try {
          window.localStorage.setItem(STORAGE_KEY, next)
        } catch {
          // not kept for the next visit; this visit still changes
        }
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
