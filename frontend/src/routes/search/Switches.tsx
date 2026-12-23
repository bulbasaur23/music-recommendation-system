import { type KeyboardEvent, useId, useRef, useState } from 'react'
import { GlossaryLink } from '@/components/GlossaryLink'
import { PART_HINTS, PART_NAMES, PARTS } from './parts'
import { PRESETS, presetOf } from './presets'

/** "What should sound alike?": four presets (an ARIA radio group: arrows move and choose),
 *  then the six parts as cards. At least one part stays on: a ranking needs something to compare. */
export function Switches({ on, onChange }: { on: string[]; onChange(on: string[]): void }) {
  const [refused, setRefused] = useState(false)
  const base = useId()
  const radios = useRef<(HTMLButtonElement | null)[]>([])
  const current = presetOf(on)
  const checked = PRESETS.findIndex((p) => p.id === current)

  function toggle(part: string) {
    const isOn = on.includes(part)
    if (isOn && on.length === 1) {
      setRefused(true)
      return
    }
    setRefused(false)
    onChange(PARTS.filter((p) => (p === part ? !isOn : on.includes(p))))
  }
  function choose(i: number) {
    setRefused(false)
    onChange([...PRESETS[i].parts])
  }
  function onKey(i: number, e: KeyboardEvent<HTMLButtonElement>) {
    const step = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0
    if (!step) return
    e.preventDefault()
    const next = (i + step + PRESETS.length) % PRESETS.length // radio groups wrap
    choose(next)
    radios.current[next]?.focus()
  }

  return (
    <>
      <div className="alike" role="group" aria-labelledby={`${base}-title`}>
        <p className="alike-title" id={`${base}-title`}>
          What should sound alike?
        </p>
        <div className="preset-bar" role="radiogroup" aria-label="Presets" data-picked={checked >= 0 ? 'true' : 'false'} style={{ ['--i' as string]: Math.max(checked, 0) }}>
          <span className="preset-thumb" aria-hidden="true" />
          {PRESETS.map((p, i) => (
            <button
              key={p.id}
              ref={(el) => {
                radios.current[i] = el
              }}
              type="button"
              role="radio"
              className="preset"
              aria-checked={i === checked}
              tabIndex={i === (checked >= 0 ? checked : 0) ? 0 : -1}
              onClick={() => choose(i)}
              onKeyDown={(e) => onKey(i, e)}
            >
              {p.label}
            </button>
          ))}
        </div>
        <div className="switch-row part-cards">
          {PARTS.map((part) => (
            // The whole card is the switch: the name labels it, the hint describes it
            <button
              key={part}
              type="button"
              className="part-card"
              aria-pressed={on.includes(part)}
              aria-labelledby={`${base}-${part}-name`}
              aria-describedby={`${base}-${part}`}
              data-cursor={PART_NAMES[part].toUpperCase()}
              onClick={() => toggle(part)}
            >
              <span className="part-name" id={`${base}-${part}-name`}>
                {PART_NAMES[part]}
              </span>
              <span className="switch-hint" id={`${base}-${part}`}>
                {PART_HINTS[part]}
              </span>
            </button>
          ))}
        </div>
        <GlossaryLink />
      </div>
      <p className="switch-note" aria-live="polite">
        {refused ? 'Keep at least one part on.' : ''}
      </p>
    </>
  )
}
