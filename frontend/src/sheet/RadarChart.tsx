import { type Pair, withUnit } from './format'

const W = 380
const H = 300
const CX = W / 2
const CY = H / 2 + 4
const R = 92
const RINGS = [25, 50, 75, 100]

const angle = (i: number) => -Math.PI / 2 + (i * Math.PI) / 3
const at = (i: number, pct: number): [number, number] => [CX + Math.cos(angle(i)) * (R * pct) / 100, CY + Math.sin(angle(i)) * (R * pct) / 100]

/** Both songs on six measured traits. Each axis is a catalog percentile (0 at the centre,
 *  100 at the rim), so tempo in BPM and loudness in dB share one scale; the labels give
 *  both songs' real values. The table under it says the same in words. */
export function RadarChart({ you, match, youName, matchName }: Pair) {
  const complete = [...you.traits, ...match.traits].every((t) => t.percentile !== null)
  const shape = (p: Pair['you']) => p.traits.map((t, i) => at(i, t.percentile ?? 0).join(',')).join(' ')
  return (
    <figure className="sheet-chart radar">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${youName} and ${matchName} on six measured traits`}>
        {RINGS.map((r) => (
          <polygon key={r} className="ring" points={you.traits.map((_, i) => at(i, r).join(',')).join(' ')} />
        ))}
        {you.traits.map((t, i) => {
          const [x, y] = at(i, 100)
          const [lx, ly] = at(i, 122)
          const cos = Math.cos(angle(i))
          const anchor = Math.abs(cos) < 0.1 ? 'middle' : cos > 0 ? 'start' : 'end'
          const other = match.traits[i]
          return (
            <g key={t.name}>
              <line className="spoke" x1={CX} y1={CY} x2={x} y2={y} />
              <text className="axis-label" x={lx} y={ly - 6} textAnchor={anchor}>
                {t.label}
              </text>
              <text className="axis-values" x={lx} y={ly + 8} textAnchor={anchor}>
                {`${t.value} vs ${withUnit(other.value, t.unit)}`}
              </text>
            </g>
          )
        })}
        {complete &&
          ([
            [you, 'you', youName],
            [match, 'match', matchName],
          ] as const).map(([p, who, name]) => (
            <g key={who}>
              <polygon className={`shape ${who}`} points={shape(p)} />
              {p.traits.map((t, i) => {
                const [x, y] = at(i, t.percentile ?? 0)
                return (
                  <circle key={t.name} className={`vertex ${who}`} cx={x} cy={y} r={4.5}>
                    <title>{`${name}: ${t.label} ${withUnit(t.value, t.unit)}, above ${t.percentile}% of the catalog`}</title>
                  </circle>
                )
              })}
            </g>
          ))}
      </svg>
      {!complete && <p className="chart-note">Not enough catalog songs to compare.</p>}
      <figcaption className="chart-legend">
        <span className="key you">{youName}</span>
        <span className="key match">{matchName}</span>
        <span className="chart-note">Centre: the lowest in the catalog. Rim: the highest.</span>
      </figcaption>
      <table className="sheet-table">
        <caption>Measured traits</caption>
        <thead>
          <tr>
            <th scope="col">Trait</th>
            <th scope="col">{youName}</th>
            <th scope="col">{matchName}</th>
          </tr>
        </thead>
        <tbody>
          {you.traits.map((t, i) => (
            <tr key={t.name}>
              <th scope="row">{t.label}</th>
              {[t, match.traits[i]].map((v, j) => (
                <td key={j}>{v.percentile === null ? withUnit(v.value, v.unit) : `${withUnit(v.value, v.unit)} (above ${v.percentile}%)`}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  )
}
