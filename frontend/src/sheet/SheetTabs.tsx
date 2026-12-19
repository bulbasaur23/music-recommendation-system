import { type KeyboardEvent, type ReactNode, useId, useRef, useState } from 'react'

export type SheetTab = { label: string; render: () => ReactNode }

/** A tab bar (ARIA tabs): arrow keys, Home and End move between tabs; only the chosen
 *  panel is rendered. */
export function SheetTabs({ tabs, label }: { tabs: SheetTab[]; label: string }) {
  const [chosen, setChosen] = useState(0)
  const base = useId()
  const buttons = useRef<(HTMLButtonElement | null)[]>([])
  const choose = (i: number) => {
    setChosen(i)
    buttons.current[i]?.focus()
  }
  function onKeyDown(e: KeyboardEvent) {
    const last = tabs.length - 1
    const next = { ArrowRight: chosen === last ? 0 : chosen + 1, ArrowLeft: chosen === 0 ? last : chosen - 1, Home: 0, End: last }[e.key]
    if (next === undefined) return
    e.preventDefault()
    choose(next)
  }
  return (
    <div className="sheet-tabs">
      <div className="sheet-tablist" role="tablist" aria-label={label} onKeyDown={onKeyDown}>
        {tabs.map((t, i) => (
          <button
            key={t.label}
            ref={(el) => {
              buttons.current[i] = el
            }}
            type="button"
            role="tab"
            id={`${base}-tab-${i}`}
            aria-selected={i === chosen}
            aria-controls={`${base}-panel`}
            tabIndex={i === chosen ? 0 : -1}
            className="sheet-tab"
            onClick={() => setChosen(i)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div className="sheet-panel" role="tabpanel" id={`${base}-panel`} aria-labelledby={`${base}-tab-${chosen}`} tabIndex={0}>
        {tabs[chosen].render()}
      </div>
    </div>
  )
}
