import { PartBars } from '@/components/PartBars'
import { useInView } from '@/components/useInView'
import { PART_NAMES, PARTS, pct, RANKS } from '@/routes/search/parts'
import { SongArt } from '@/routes/search/SongArt'
import type { Example } from './useExample'

/** Numbers per song in each group (backend `GROUP_DIMS`: app/audio/analyze.py). */
const GROUP_SIZES: Record<string, number> = { timbre: 55, rhythm: 21, harmony: 38, dynamics: 8, genre: 18, clap: 512 }
const TOTAL = Object.values(GROUP_SIZES).reduce((a, b) => a + b, 0) // 652

/** "How it works" as the five steps a song goes through, each with one value from the
 *  example. The stages draw in once, left to right, when the list scrolls into view. */
export function Pipeline({ ex }: { ex: Example }) {
  const [ref, seen] = useInView<HTMLOListElement>()
  const ready = ex.state === 'ready' ? ex : undefined
  const closest = ready?.recs.results[0]
  const tempo = ready?.recs.query_profile?.traits.find((t) => t.name === 'tempo')
  return (
    <ol className="pipeline" ref={ref} data-seen={seen ? 'true' : 'false'}>
      <li className="pipeline-stage">
        <h3 className="home-h3">A 30-second preview</h3>
        <p>Segue starts from the song's 30-second preview from Apple, or from your own file.</p>
        {ready && (
          <p className="pipeline-value home-step-sample">
            <SongArt song={ready.you} className="home-step-art" />
            <span>
              {ready.you.title}, {ready.you.artist}
            </span>
          </p>
        )}
      </li>
      <li className="pipeline-stage">
        <h3 className="home-h3">Measured in 30-second windows</h3>
        <p>A preview is one window. An uploaded song is measured in up to four windows spread across it, then averaged.</p>
        {tempo?.value != null && (
          <p className="pipeline-value">
            {Math.round(tempo.value)} BPM{tempo.percentile != null ? `, faster than ${tempo.percentile}% of the catalog` : ''}
          </p>
        )}
      </li>
      <li className="pipeline-stage">
        <h3 className="home-h3">Six groups, {TOTAL} numbers</h3>
        <p>The audio is measured, not the tags: four groups from the signal, two from the CLAP model.</p>
        <ul className="pipeline-groups" aria-label="Numbers in each group">
          {PARTS.map((part) => (
            <li key={part} style={{ ['--share' as string]: String(GROUP_SIZES[part] / 512) }}>
              <span>{PART_NAMES[part]}</span> <span className="pipeline-count">{GROUP_SIZES[part]}</span>
            </li>
          ))}
        </ul>
      </li>
      <li className="pipeline-stage">
        <h3 className="home-h3">Compared by cosine similarity</h3>
        <p>Each group is compared on its own. The score is a weighted average of the parts you switch on; overall sound counts most.</p>
        {ready && closest && (
          <div className="pipeline-value">
            <p>
              {ready.you.title} and {closest.song.title}:
            </p>
            <PartBars breakdown={closest.breakdown} />
          </div>
        )}
      </li>
      <li className="pipeline-stage">
        <h3 className="home-h3">Ten closest</h3>
        <p>The ten catalog songs with the highest scores, each with an explanation.</p>
        {ready && (
          <ul className="home-step-list pipeline-value">
            {ready.recs.results.slice(0, 3).map((m, r) => (
              <li key={m.song.itunes_track_id}>
                {RANKS[r]}: {m.song.title} ({pct(m.score)})
              </li>
            ))}
          </ul>
        )}
      </li>
    </ol>
  )
}
