import { PARTS } from '@/routes/search/parts'

/** Fixed heights before any song's scores arrive: a little rhythm, not a measurement. */
const RESTING = [0.55, 0.8, 0.45, 0.95, 0.6, 0.7]
const FLOOR = 0.18 // every bar stays visible

/** Segue's mark: six bars, one per part of the sound (timbre … overall sound). With `scores`
 *  (a match's part scores) the bars take those heights once (`data-ready` lets CSS grow them). */
export function PartsMark({ scores }: { scores?: Record<string, number> }) {
  const heights = PARTS.map((part, i) => (scores ? Math.max(FLOOR, Math.min(1, scores[part] ?? 0)) : RESTING[i]))
  return (
    <span className="parts-mark" aria-hidden="true" data-ready={scores ? 'true' : undefined}>
      {heights.map((h, i) => (
        <span key={PARTS[i]} className="parts-mark-bar" style={{ ['--h' as string]: String(Math.round(h * 1000) / 1000), ['--n' as string]: i }} />
      ))}
    </span>
  )
}
