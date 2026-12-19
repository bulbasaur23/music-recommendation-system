import { useRef, type KeyboardEvent } from 'react'
import { pct, RANKS } from '@/routes/search/parts'
import { notePositions, staffLines } from './staff'

export type StaffMatch = { title: string; artist: string; score: number }

const W = 600
const H = 150
const R = 9 // note head radius (viewBox units)

/** The matches as notes on a five-line staff: left to right by rank, higher = more alike.
 *  One note is in the tab order (roving tabindex); arrows move, Enter or Space picks. */
export function MatchStaff({
  matches,
  label,
  active = 0,
  onPick,
}: {
  matches: StaffMatch[]
  label: string
  active?: number
  onPick?: (i: number) => void
}) {
  const notes = useRef<(SVGGElement | null)[]>([])
  if (matches.length === 0) return null
  const points = notePositions(matches.map((m) => m.score), W, H)
  const lines = staffLines(H)
  const current = Math.min(Math.max(active, 0), matches.length - 1)
  const step = W / matches.length

  const move = (from: number, to: number) => {
    const next = Math.min(Math.max(to, 0), matches.length - 1)
    if (next !== from) notes.current[next]?.focus()
  }
  const onKey = (i: number) => (e: KeyboardEvent<SVGGElement>) => {
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') { e.preventDefault(); move(i, i + 1) }
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') { e.preventDefault(); move(i, i - 1) }
    else if (e.key === 'Home') { e.preventDefault(); move(i, 0) }
    else if (e.key === 'End') { e.preventDefault(); move(i, matches.length - 1) }
    else if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onPick?.(i) }
  }

  return (
    <svg className="match-staff" viewBox={`0 0 ${W} ${H}`} role="group" aria-label={label} preserveAspectRatio="xMidYMid meet">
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
            tabIndex={i === current ? 0 : -1}
            aria-label={`${RANKS[i] ?? `Match ${i + 1}`}: ${m.title}, ${m.artist}, ${pct(m.score)}`}
            aria-current={i === current ? 'true' : undefined}
            data-closest={i === 0 ? 'true' : undefined}
            onClick={() => onPick?.(i)}
            onKeyDown={onKey(i)}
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
  )
}
