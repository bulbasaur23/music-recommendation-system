import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import type { ProfileOut } from '@/api/types'
import { PartBars } from '@/components/PartBars'
import { MAP_CAPTION } from '@/map/caption'
import { MiniMap } from '@/map/MiniMap'
import { PART_HINTS, PART_NAMES, PARTS, pct, RANKS } from '@/routes/search/parts'
import { searchLine } from '@/routes/search/scope'
import { SongArt } from '@/routes/search/SongArt'
import { AnalysisSheet, type SheetPair } from '@/sheet/AnalysisSheet'
import { WhyTheyMatch } from '@/sheet/WhyTheyMatch'
import { FORMATS, UPLOAD_MAX_MB } from '@/upload/formats'
import { howMany, type Example } from './useExample'

type Ready = Extract<Example, { state: 'ready' }>

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section className="home-section" id={id} aria-labelledby={`${id}Title`}>
      <h2 className="home-h2" id={`${id}Title`}>
        {title}
      </h2>
      {children}
    </section>
  )
}

const NOT_READY = 'The example song appears here once the catalog answers.'

/** Section 2: the three real steps, each with a small piece of the real example. */
export function Steps({ ex }: { ex: Example }) {
  const ready = ex.state === 'ready' ? ex : undefined
  const closest = ready?.recs.results[0]
  return (
    <Section id="how" title="How it works">
      <ol className="home-steps">
        <li>
          <h3 className="home-h3">Search or upload</h3>
          <p>Type a title or an artist and pick the song, or upload a file of your own.</p>
          {ready && (
            <p className="home-step-sample">
              <SongArt song={ready.you} className="home-step-art" />
              <span>
                {ready.you.title}, {ready.you.artist}
              </span>
            </p>
          )}
        </li>
        <li>
          <h3 className="home-h3">Measured in six parts</h3>
          <p>The audio is measured, not the tags: timbre, rhythm, harmony and dynamics, plus the CLAP model's reading of genre and overall sound.</p>
          {closest && <PartBars breakdown={closest.breakdown} />}
        </li>
        <li>
          <h3 className="home-h3">Ten closest, with why</h3>
          <p>You get the ten catalog songs that score highest on the parts you switch on, and each match explains itself.</p>
          {ready && (
            <ul className="home-step-list">
              {ready.recs.results.slice(0, 3).map((m, r) => (
                <li key={m.song.itunes_track_id}>
                  {RANKS[r]}: {m.song.title} ({pct(m.score)})
                </li>
              ))}
            </ul>
          )}
        </li>
      </ol>
    </Section>
  )
}

const trait = (p: ProfileOut, name: string) => p.traits.find((t) => t.name === name)
const ofCatalog = (word: string, percentile: number | null | undefined) => (percentile == null ? '' : `, ${word} than ${percentile}% of the catalog`)

/** One measured value of the example song per part, in a plain sentence. */
function measured(part: string, title: string, p: ProfileOut): string | null {
  const t = (name: string) => trait(p, name)
  switch (part) {
    case 'timbre': {
      const b = t('brightness')
      return b ? `${title}: brightness ${Math.round(b.value).toLocaleString('en-US')} Hz${ofCatalog('brighter', b.percentile)}.` : null
    }
    case 'rhythm': {
      const b = t('tempo')
      return b ? `${title}: ${Math.round(b.value)} BPM${ofCatalog('faster', b.percentile)}.` : null
    }
    case 'harmony':
      return p.key ? `${title}: in ${p.key}.` : null
    case 'dynamics': {
      const b = t('loudness_range')
      return b ? `${title}: loudness range ${Math.round(b.value * 10) / 10} dB${ofCatalog('wider', b.percentile)}.` : null
    }
    case 'genre': {
      const g = p.genres[0]
      return g ? `${title}: the model's top guess is ${g.name} (${pct(g.score)}).` : null
    }
    case 'clap':
      return p.seconds_analysed ? `${title}: ${Math.round(p.seconds_analysed)} seconds of audio heard as a whole.` : null
    default:
      return null
  }
}

/** Section 3: a first glossary of the six parts, each with the example song's own value. */
export function SixParts({ ex }: { ex: Example }) {
  const profile = ex.state === 'ready' ? ex.recs.query_profile : null
  return (
    <Section id="parts" title="The six parts, in plain words">
      <p className="home-intro">Every match is scored on six groups of measurements. Switch any of them off on the search page to change what counts.</p>
      <div className="home-parts">
        {PARTS.map((part) => {
          const line = profile && ex.state === 'ready' ? measured(part, ex.you.title, profile) : null
          return (
            <div className="home-part" key={part}>
              <h3 className="home-h3">{PART_NAMES[part]}</h3>
              <p>{PART_HINTS[part]}</p>
              {line && <p className="home-part-value">{line}</p>}
            </div>
          )
        })}
      </div>
    </Section>
  )
}

/** Section 4: the explanation for the example and its closest match; the full sheet a click away. */
export function WhySection({ ex, index = 0 }: { ex: Example; index?: number }) {
  const [open, setOpen] = useState(false)
  const ready: Ready | undefined = ex.state === 'ready' ? ex : undefined
  const rank = ready ? Math.min(Math.max(index, 0), ready.recs.results.length - 1) : 0
  const m = ready?.recs.results[rank]
  const pair: SheetPair | undefined =
    ready && m && ready.recs.query_profile && m.profile
      ? { you: ready.you, youProfile: ready.recs.query_profile, match: m.song, matchProfile: m.profile, score: m.score, breakdown: m.breakdown, rank, layout: ready.recs.map_computed_at }
      : undefined
  return (
    <Section id="why" title="Why a match matches">
      {pair ? (
        <>
          <p className="home-intro">
            {pair.you.title} and its {rank === 0 ? 'closest match' : `${RANKS[rank] ?? `match ${rank + 1}`} match`}, {pair.match.title}: the parts most and least alike, in simple words and then in musical terms. It follows the example above.
          </p>
          <div className="home-why">
            <WhyTheyMatch pair={pair} />
          </div>
          <button type="button" className="home-button" onClick={() => setOpen(true)}>
            Compare these two
          </button>
          {open && <AnalysisSheet pair={pair} onClose={() => setOpen(false)} />}
        </>
      ) : (
        <p className="home-intro">{NOT_READY}</p>
      )}
    </Section>
  )
}

/** Section 5: the catalog map, the example and its matches marked. */
export function MapSection({ ex }: { ex: Example }) {
  const ready = ex.state === 'ready' && ex.at ? ex : undefined
  return (
    <Section id="map" title="The song map">
      <p className="home-intro">Each dot is a song in the catalog, placed by how it sounds. The example song and its matches are marked.</p>
      {ready ? (
        <div className="home-map">
          <MiniMap songs={ready.songs} example={ready.at!} matches={ready.placed} label={`Song map: ${ready.you.title} and its ${howMany(ready.recs.results.length)} closest matches`} />
        </div>
      ) : (
        <p className="home-intro">{NOT_READY}</p>
      )}
      <p className="home-caption">{MAP_CAPTION}</p>
    </Section>
  )
}

/** Section 6: the catalog's real size, what is in it and how it changes. */
export function CatalogSection({ ex }: { ex: Example }) {
  return (
    <Section id="catalog" title="What's in the catalog">
      <p className="home-intro">{searchLine(ex.total)}</p>
      <p className="home-intro">
        Each crawl adds new releases first, then chart songs, then older songs by the same artists. When the catalog is full, the songs nobody has asked for in the longest time make room. Recent chart songs, this season's releases, songs visitors added in the last 30 days and famous artists' top tens are kept.
      </p>
    </Section>
  )
}

/** Section 7: uploads. */
export function UploadSection() {
  return (
    <Section id="upload" title="Bring your own song">
      <p className="home-intro">Upload a recording and Segue measures it the same way as the catalog, then finds its ten closest songs. The file is analysed and deleted: it is never stored and never placed on the map.</p>
      <ul className="home-formats">
        {FORMATS.map((f) => (
          <li key={f.id}>{f.label}</li>
        ))}
      </ul>
      <p className="home-intro">Up to {UPLOAD_MAX_MB} MB: a whole song as MP3, about two minutes as WAV.</p>
      <Link to="/search" className="home-button">
        Upload a song
      </Link>
    </Section>
  )
}

/** Section 8: what Segue doesn't do. */
export function Limits() {
  return (
    <Section id="limits" title="Plain limits">
      <ul className="home-limits">
        <li>Segue plays no audio. Each match links to Apple Music, where you can listen.</li>
        <li>Scores are averages over the parts switched on, so even a close match rarely gets near 100%.</li>
        <li>The catalog holds English-language music only.</li>
        <li>A match is close in measured sound, not in lyrics, mood or era.</li>
      </ul>
    </Section>
  )
}
