import { useEffect, useState } from 'react'
import { PART_NAMES, PARTS, pct } from '@/routes/search/parts'

/** How alike two songs are in each of the six parts, as bars that grow in once.
 *  Parts switched off stay listed, greyed, with "(off)". */
export function PartBars({ breakdown, on = PARTS }: { breakdown: Record<string, number>; on?: string[] }) {
  const [grown, setGrown] = useState(false)
  useEffect(() => {
    const id = requestAnimationFrame(() => setGrown(true)) // let the bars grow in from zero
    return () => cancelAnimationFrame(id)
  }, [])
  return (
    <ul className="part-bars" aria-label="Similarity in each part">
      {PARTS.map((g) => {
        const v = breakdown[g] ?? 0
        const off = !on.includes(g)
        return (
          <li key={g} className={off ? 'off' : undefined}>
            <span>{off ? `${PART_NAMES[g]} (off)` : PART_NAMES[g]}</span>
            <span className="track" aria-hidden="true">
              <span className="fill" style={{ transform: `scaleX(${grown ? Math.min(1, Math.max(0, v)) : 0})` }} />
            </span>
            <span className="pct">{pct(Math.max(0, v))}</span>
          </li>
        )
      })}
    </ul>
  )
}
