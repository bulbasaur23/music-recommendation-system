import { useRef, useState, type FocusEvent, type KeyboardEvent } from 'react'
import { pct, RANKS } from '@/routes/search/parts'
import { notePositions, staffLines } from './staff'

export type StaffMatch = { title: string; artist: string; score: number }

const W = 600
const H = 150
const R = 9 // note head radius (viewBox units)

const describe = (m: StaffMatch, i: number) => `${RANKS[i] ?? `Match ${i + 1}`}: ${m.title}, ${m.artist}, ${pct(m.score)}`

/** The matches as notes on a five-line staff: left to right by rank, higher = more alike.
 *  One note is in the tab order (roving tabindex, following focus); arrows move, Enter or
 *  Space picks. The focused or hovered note is written out under the staff.
 *  `active`: the note the page is showing (marked `aria-current`); `onFocusNote` lets the
 *  page follow the keyboard. */
export function MatchStaff({
  matches,
  label,
  active,
  onPick,
  onFocusNote,
}: {
  matches: StaffMatch[]
  label: string
  active?: number
  onPick?: (i: number) => void
  onFocusNote?: (i: number) => void
}) {
  const notes = useRef<(SVGGElement | null)[]>([])
  const svg = useRef<SVGSVGElement | null>(null)
  const [focused, setFocused] = useState<number | null>(null)
  const [hovered, setHovered] = useState<number | null>(null)
  if (matches.length === 0) return null
  const last = matches.length - 1
  const points = notePositions(matches.map((m) => m.score), W, H)
  const lines = staffLines(H)
  const step = W / matches.length
  const current = active === undefined ? undefined : Math.min(Math.max(active, 0), last)
  const tabStop = focused ?? current ?? 0
  const shown = hovered ?? focused

  const move = (from: number, to: number) => {
    const next = Math.min(Math.max(to, 0), last)
    if (next !== from) notes.current[next]?.focus()
  }
  const onKey = (i: number) => (e: KeyboardEvent<SVGGElement>) => {
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') { e.preventDefault(); move(i, i + 1) }
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') { e.preventDefault(); move(i, i - 1) }
    else if (e.key === 'Home') { e.preventDefault(); move(i, 0) }
    else if (e.key === 'End') { e.preventDefault(); move(i, last) }
    else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onPick?.(i) }
  }
  const onBlur = (e: FocusEvent<SVGGElement>) => {
    if (!svg.current?.contains(e.relatedTarget as Node | null)) setFocused(null) // focus left the staff
  }

  return (
    <div className="match-staff-wrap">
      <svg ref={svg} className="match-staff" viewBox={`0 0 ${W} ${H}`} role="group" aria-label={label} preserveAspectRatio="xMidYMid meet" onMouseLeave={() => setHovered(null)}>
        {lines.map((y) => (
          <line key={y} className="staff-line" x1={0} x2={W} y1={y} y2={y} aria-hidden="true" />
        ))}
        {matches.map((m, i) => {
          const { x, y } = points[i]
          return (
            <g
              key={`${i}-${m.title}`}
              ref={(el) => { notes.current[i] = el }}
              className="staff-note"
              role="button"
              tabIndex={i === tabStop ? 0 : -1}
              aria-label={describe(m, i)}
              aria-current={i === current ? 'true' : undefined}
              data-closest={i === 0 ? 'true' : undefined}
              onClick={() => onPick?.(i)}
              onKeyDown={onKey(i)}
              onFocus={() => {
                setFocused(i)
                onFocusNote?.(i)
              }}
              onBlur={onBlur}
              onMouseEnter={() => setHovered(i)}
            >
              {/* a stem, as on a printed score: up from the head */}
              <line className="staff-stem" x1={x + R - 1} x2={x + R - 1} y1={y} y2={y - 34} aria-hidden="true" />
              <ellipse className="staff-head" cx={x} cy={y} rx={R + 2} ry={R} transform={`rotate(-20 ${x} ${y})`} />
              {/* the whole column is the tap area: 30 px wide even on a 390 px phone */}
              <rect className="staff-hit" x={x - step / 2} y={0} width={step} height={H} />
            </g>
          )
        })}
      </svg>
      {/* the note in hand, written out (screen readers already hear it as the note's name) */}
      <p className="staff-caption" aria-hidden="true">
        {shown === null ? '\u00a0' : describe(matches[shown], shown)}
      </p>
    </div>
  )
}
