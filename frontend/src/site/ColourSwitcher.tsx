import { THEMES } from '@/theme/palettes'
import { useTheme } from '@/theme/useTheme'

/** The navbar's palette buttons: each palette's main colour, as in the prototype. */
export function ColourSwitcher() {
  const { theme, setTheme } = useTheme()
  return (
    <div className="palette-matrix-switcher" role="group" aria-label="Main colour">
      <span className="switcher-title" aria-hidden="true">Main colour:</span>
      {Object.values(THEMES).map((t) => (
        <button
          key={t.name}
          type="button"
          className={`color-choice-btn${theme.name === t.name ? ' active' : ''}`}
          data-cursor={t.label.toUpperCase()}
          aria-pressed={theme.name === t.name}
          onClick={() => setTheme(t.name)}
        >
          <span className="swatch-pip" aria-hidden="true" style={{ backgroundColor: t.source[0] }} />
          {t.label}
        </button>
      ))}
    </div>
  )
}
