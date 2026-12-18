import { useState } from 'react'
import { PART_NAMES, PARTS } from './parts'

/** The six on/off switches. At least one stays on: a ranking needs something to compare. */
export function Switches({ on, onChange }: { on: string[]; onChange(on: string[]): void }) {
  const [refused, setRefused] = useState(false)
  function toggle(part: string) {
    const isOn = on.includes(part)
    if (isOn && on.length === 1) {
      setRefused(true)
      return
    }
    setRefused(false)
    onChange(PARTS.filter((p) => (p === part ? !isOn : on.includes(p))))
  }
  return (
    <>
      <div className="switch-row" role="group" aria-label="Parts that count">
        <span className="switch-label" aria-hidden="true">
          Parts that count:
        </span>
        {PARTS.map((part) => (
          <button
            key={part}
            type="button"
            className="filter-chip"
            aria-pressed={on.includes(part)}
            data-cursor={PART_NAMES[part].toUpperCase()}
            onClick={() => toggle(part)}
          >
            {PART_NAMES[part]}
          </button>
        ))}
      </div>
      <p className="switch-note" aria-live="polite">
        {refused ? 'Keep at least one part on.' : ''}
      </p>
    </>
  )
}
