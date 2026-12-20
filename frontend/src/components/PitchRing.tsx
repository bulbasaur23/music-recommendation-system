import type { ProfileOut } from '@/api/types'
import { ringBars } from './ringGeometry'

const SIZE = 260
const C = SIZE / 2
const INNER = 34 // empty middle
const MAX = 78 // longest bar
const BAR = 5

const keyOf = (p: ProfileOut) => p.key ?? 'no clear key'
const pct = (v: number) => `${Math.round(v * 100)}%`

/** Both songs' 12-note pitch profiles as bars round the circle of fifths, drawn over each
 *  other (`--chart-you`, `--chart-match`). A new match grows its bars to their new lengths
 *  (transform only). A table under it gives every value for screen readers. */
export function PitchRing({ you, match, youName, matchName }: { you: ProfileOut; match: ProfileOut; youName: string; matchName: string }) {
  if (you.chroma.length !== 12 || match.chroma.length !== 12) return <p className="ring-none">No pitch profile was measured for this pair.</p>
  const peak = Math.max(...you.chroma, ...match.chroma)
  const floor = Math.min(...you.chroma, ...match.chroma)
  const mine = ringBars(you.chroma, peak, floor) // drawn stretched, so the shape shows
  const theirs = ringBars(match.chroma, peak, floor)
  const share = (chroma: number[]) => ringBars(chroma, peak) // the table: plain shares of the strongest note
  const [mineShare, theirShare] = [share(you.chroma), share(match.chroma)]
  const label = `Pitch profiles around the circle of fifths: ${youName} in ${keyOf(you)}, ${matchName} in ${keyOf(match)}`
  return (
    <figure className="pitch-ring">
      <svg viewBox={`0 0 ${SIZE} ${SIZE}`} role="img" aria-label={label} className="pitch-ring-svg">
        <circle className="ring-guide" cx={C} cy={C} r={INNER} />
        <circle className="ring-guide" cx={C} cy={C} r={INNER + MAX} />
        {mine.map((b, i) => (
          <g key={b.note} transform={`rotate(${b.angle} ${C} ${C})`}>
            <rect className="ring-bar ring-bar-you" x={C - BAR - 0.5} y={C - INNER - MAX} width={BAR} height={MAX} rx={2} style={{ ['--len' as string]: String(Math.round(b.length * 1000) / 1000) }} />
            <rect className="ring-bar ring-bar-match" x={C + 0.5} y={C - INNER - MAX} width={BAR} height={MAX} rx={2} style={{ ['--len' as string]: String(Math.round(theirs[i].length * 1000) / 1000) }} />
            <text className="ring-note" x={C} y={C - INNER - MAX - 8} textAnchor="middle" transform={`rotate(${-b.angle} ${C} ${C - INNER - MAX - 12})`}>
              {b.note}
            </text>
          </g>
        ))}
      </svg>
      <figcaption className="pitch-ring-caption">
        {youName} is in {keyOf(you)}, {matchName} in {keyOf(match)}.{' '}
        <span className="pitch-ring-scale">Bars run from the quietest note of the two songs to the strongest.</span>
      </figcaption>
      <table className="sr-only" aria-label={`Pitch profile, each note as a share of the strongest note: ${youName} and ${matchName}`}>
        <thead>
          <tr>
            <th scope="col">Note</th>
            <th scope="col">{youName}</th>
            <th scope="col">{matchName}</th>
          </tr>
        </thead>
        <tbody>
          {mineShare.map((b, i) => (
            <tr key={b.note}>
              <th scope="row">{b.note}</th>
              <td>{pct(b.length)}</td>
              <td>{pct(theirShare[i].length)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  )
}
