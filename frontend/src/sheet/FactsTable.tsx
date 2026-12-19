import type { ProfileOut } from '@/api/types'
import { DASH, type Pair, withUnit } from './format'

const tempo = (p: ProfileOut) => {
  const t = p.traits.find((x) => x.name === 'tempo')
  return t ? withUnit(t.value, t.unit) : DASH
}
const genres = (p: ProfileOut) => (p.genres.length ? p.genres.map((g) => `${g.name} ${Math.round(g.score * 100)}%`).join(', ') : DASH)

const ROWS: [string, (p: ProfileOut) => string][] = [
  ['Tempo', tempo],
  ['Key', (p) => p.key ?? DASH],
  ['Genres', genres],
  ['Seconds analysed', (p) => (p.seconds_analysed === null ? DASH : `${p.seconds_analysed} s`)],
]

/** The plain numbers behind the charts, side by side. */
export function FactsTable({ you, match, youName, matchName }: Pair) {
  return (
    <table className="sheet-table facts">
      <caption>Facts</caption>
      <thead>
        <tr>
          <th scope="col">
            <span className="sr-only">Fact</span>
          </th>
          <th scope="col">{youName}</th>
          <th scope="col">{matchName}</th>
        </tr>
      </thead>
      <tbody>
        {ROWS.map(([label, value]) => (
          <tr key={label}>
            <th scope="row">{label}</th>
            <td>{value(you)}</td>
            <td>{value(match)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
