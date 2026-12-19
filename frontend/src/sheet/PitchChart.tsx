import { DASH, NOTES, type Pair } from './format'

const W = 380
const H = 200
const BASE = 168
const TOP = 16
const SLOT = (W - 20) / 12

/** How strongly each of the 12 pitch classes sounds in each song, side by side per note.
 *  Bars are scaled to the stronger song's loudest note, so the two can be compared. */
export function PitchChart({ you, match, youName, matchName }: Pair) {
  const peak = Math.max(...you.chroma, ...match.chroma, 1e-9)
  const height = (v: number) => ((BASE - TOP) * v) / peak
  const bars = (chroma: number[], who: 'you' | 'match', name: string) =>
    chroma.map((v, i) => {
      const h = height(v)
      const x = 10 + i * SLOT + (who === 'you' ? 3 : SLOT / 2)
      return (
        <rect key={`${who}-${i}`} className={`bar ${who}`} x={x} y={BASE - h} width={SLOT / 2 - 4} height={h} rx={2}>
          <title>{`${name}: ${NOTES[i]} ${Math.round((v / peak) * 100)}% of the strongest note`}</title>
        </rect>
      )
    })
  return (
    <figure className="sheet-chart pitch">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Pitch profile of ${youName} and ${matchName}, C to B`}>
        <line className="baseline" x1={10} y1={BASE} x2={W - 10} y2={BASE} />
        {bars(you.chroma, 'you', youName)}
        {bars(match.chroma, 'match', matchName)}
        {NOTES.map((n, i) => (
          <text key={n} className="axis-label" x={10 + i * SLOT + SLOT / 2} y={BASE + 18} textAnchor="middle">
            {n}
          </text>
        ))}
      </svg>
      <figcaption className="chart-legend">
        <span className="key you">{`${youName}: ${you.key ?? DASH}`}</span>
        <span className="key match">{`${matchName}: ${match.key ?? DASH}`}</span>
      </figcaption>
      {[
        [you, youName],
        [match, matchName],
      ].map(([p, name]) =>
        (p as Pair['you']).chroma.length === 0 ? (
          <p key={name as string} className="chart-note">{`No pitch profile for ${name as string}.`}</p>
        ) : null,
      )}
    </figure>
  )
}
