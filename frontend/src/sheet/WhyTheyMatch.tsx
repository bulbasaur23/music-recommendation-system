import { GlossaryLink } from '@/components/GlossaryLink'
import { PARTS, pct, RANKS } from '@/routes/search/parts'
import { explain, type PartLine } from './explain'
import type { SheetPair } from './AnalysisSheet'

const COUNT = ['no', 'one', 'two', 'three', 'four', 'five', 'six']

function Part({ line }: { line: PartLine }) {
  return (
    <li className={`why-part why-${line.level.replace(' ', '-')}`}>
      <h4>
        {line.name}: {line.level}
      </h4>
      <p className="why-simple">{line.simple}</p>
      <p className="why-musical">{line.musical}</p>
    </li>
  )
}

/** The sheet's first tab: why the two songs sound alike, part by part, in simple words and in
 *  musical terms (stage 5 Task 8, the user's request instead of explaining inside the rows). */
export function WhyTheyMatch({ pair }: { pair: SheetPair }) {
  const on = pair.on ?? PARTS
  const { alike, least } = explain({ you: pair.youProfile, match: pair.matchProfile, breakdown: pair.breakdown, youName: pair.you.title, matchName: pair.match.title }, on)
  return (
    <div className="why">
      <p className="why-lead">
        {RANKS[pair.rank] ?? 'Match'}: {pct(pair.score)} overall, {on.length === 1 ? 'from the one part switched on.' : `the weighted average of the ${COUNT[on.length] ?? on.length} parts switched on.`}
        {on.length > 1 && on.includes('clap') && ' Overall sound counts most.'}
      </p>
      {alike.length > 0 && (
        <>
          <h3 className="why-head" id="why-alike">
            Closest parts
          </h3>
          <ul className="why-list" aria-labelledby="why-alike">
            {alike.map((l) => (
              <Part key={l.part} line={l} />
            ))}
          </ul>
        </>
      )}
      {least && (
        <>
          <h3 className="why-head" id="why-least">
            Furthest part
          </h3>
          <ul className="why-list" aria-labelledby="why-least">
            <Part line={least} />
          </ul>
        </>
      )}
      <p className="chart-note">Scores below zero show as 0% but still pull the overall average down. The simple line comes first; the measured values follow, this match first, then your song.</p>
      <GlossaryLink />
    </div>
  )
}
