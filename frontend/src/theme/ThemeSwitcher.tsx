import { useId } from 'react'
import { THEMES } from './palettes'
import { useTheme } from './useTheme'

/** Pick one of the three palettes (the style page, and dev builds, until one is chosen). */
export function ThemeSwitcher() {
  const { theme, setTheme } = useTheme()
  const group = useId() // two switchers on one page must not share a radio group
  return (
    <fieldset className="flex flex-wrap items-center gap-2">
      <legend className="sr-only">Colour theme</legend>
      {Object.values(THEMES).map((t) => (
        <label
          key={t.name}
          className="flex cursor-pointer items-center gap-2 rounded-full border px-3 py-1.5 text-sm has-checked:border-primary has-focus-visible:ring-2 has-focus-visible:ring-ring"
        >
          <input
            type="radio"
            name={group}
            value={t.name}
            checked={theme.name === t.name}
            onChange={() => setTheme(t.name)}
            className="sr-only"
          />
          <span aria-hidden="true" className="flex">
            {t.source.map((c) => (
              <span key={c} className="-ml-1 size-3 rounded-full ring-1 ring-black/40 first:ml-0" style={{ background: c }} />
            ))}
          </span>
          {t.label}
        </label>
      ))}
    </fieldset>
  )
}
