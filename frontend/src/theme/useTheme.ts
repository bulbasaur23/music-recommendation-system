import { createContext, useContext } from 'react'
import type { Theme, ThemeName } from './palettes'

export type ThemeState = { theme: Theme; setTheme: (name: ThemeName) => void }

export const ThemeContext = createContext<ThemeState | null>(null)

export function useTheme(): ThemeState {
  const state = useContext(ThemeContext)
  if (!state) throw new Error('useTheme needs a <ThemeProvider> above it')
  return state
}
