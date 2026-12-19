import { useMemo, useState } from 'react'
import { useMap, useMapCatchUp, useRecommendations } from '@/api/hooks'
import type { SongOut } from '@/api/types'
import { PartBars } from '@/components/PartBars'
import { MAP_CAPTION } from '@/map/caption'
import { MiniMap } from '@/map/MiniMap'
import { AnalysisSheet } from '@/sheet/AnalysisSheet'
import { pct, pickExample, RANKS } from './exampleSong'

function Picked({ song, mark }: { song: SongOut; mark: 'A' | 'B' }) {
  return (
    <div className="picked">
      <span className={`swatch${mark === 'B' ? ' b' : ''}`} aria-hidden="true">
        {mark}
      </span>
      <span className="who">
        <span className="t">{song.title}</span>
        <span className="a">{song.artist}</span>
      </span>
    </div>
  )
}

function Message({ children, busy = false }: { children: string; busy?: boolean }) {
  return (
    <p className="analysis-message" role={busy ? 'status' : undefined}>
      {children}
    </p>
  )
}

/** The hero's Analysis section on live data: one catalog song with its closest matches,
 *  and that song against its closest match. Asks with touch=false, so showing it here
 *  doesn't count as anyone using those songs. */
export function AnalysisSection() {
  const map = useMap()
  const [comparing, setComparing] = useState(false)
  const songs = map.data?.songs
  const exampleId = songs ? pickExample(songs) : undefined
  const recs = useRecommendations(exampleId === undefined ? undefined : { trackId: exampleId }, { k: 3, touch: false })
  useMapCatchUp(recs.data?.map_computed_at) // matches placed on a newer layout: fetch that map
  // Same objects between renders, so the mini map draws once per change, not on every render
  const exampleAt = useMemo(() => {
    const i = songs && exampleId !== undefined ? songs.id.indexOf(exampleId) : -1
    return songs && i >= 0 ? { x: songs.x[i], y: songs.y[i] } : undefined
  }, [songs, exampleId])
  const placed = useMemo(() => recs.data?.results.flatMap((m) => (m.song.map ? [m.song.map] : [])) ?? [], [recs.data])

  let body: React.ReactNode
  if (map.isError || recs.isError) body = <Message>The example isn't available right now.</Message>
  else if (map.isPending || (exampleId !== undefined && recs.isPending)) body = <Message busy>Loading the example…</Message>
  else if (!songs || exampleId === undefined || !recs.data?.results.length) body = <Message>No example to show yet.</Message>
  else {
    const i = songs.id.indexOf(exampleId)
    const built: SongOut = {
      track_id: exampleId,
      itunes_track_id: 0,
      title: songs.title[i],
      artist: songs.artist[i],
      album: null,
      itunes_genre: songs.itunes_genre[i],
      artwork_url: songs.artwork_url[i],
      preview_url: null,
      track_view_url: null,
      map: exampleAt ?? null,
    }
    // The answer's own record of the song has its Apple Music link; the map gives the rest
    const example: SongOut = recs.data.query ? { ...recs.data.query, map: exampleAt ?? recs.data.query.map } : built
    const matches = recs.data.results
    const closest = matches[0]
    body = (
      <div className="analysis-grid">
        <article className="analysis-card">
          <h3>One song</h3>
          <p className="card-lede">What the analysis found in a single song, and where it sits among the rest of the catalog.</p>
          <div className="picked-row">
            <Picked song={example} mark="A" />
          </div>
          <MiniMap songs={songs} example={example.map!} matches={placed} label={`Song map: ${example.title} and its three closest matches`} />
          <p className="chart-note">{MAP_CAPTION}</p>
          <ol className="near-list">
            {matches.map((m, r) => (
              <li key={m.song.itunes_track_id}>
                {RANKS[r]}: {m.song.title}, {m.song.artist} ({pct(m.score)})
              </li>
            ))}
          </ol>
        </article>

        <article className="analysis-card">
          <h3>Compare two songs</h3>
          <p className="card-lede">How alike two songs are overall and in each of the six parts.</p>
          <div className="picked-row">
            <Picked song={example} mark="A" />
            <Picked song={closest.song} mark="B" />
          </div>
          <div className="overall">
            <span className="big">{pct(closest.score)}</span>
            <span className="what">alike overall; B is A’s closest match</span>
          </div>
          <PartBars breakdown={closest.breakdown} />
          {recs.data.query_profile && closest.profile && (
            <button type="button" className="filter-chip compare-button" onClick={() => setComparing(true)}>
              Compare these two
            </button>
          )}
          {comparing && recs.data.query_profile && closest.profile && (
            <AnalysisSheet
              pair={{ you: example, youProfile: recs.data.query_profile, match: closest.song, matchProfile: closest.profile, score: closest.score, breakdown: closest.breakdown, rank: 0, layout: recs.data.map_computed_at }}
              onClose={() => setComparing(false)}
            />
          )}
          <p className="card-note">
            Scores are averages over the six parts, so even a close match rarely gets near 100%. The catalog has {map.data!.total.toLocaleString('en')} songs.
          </p>
        </article>
      </div>
    )
  }

  return (
    <section className="analysis-section" id="analysis" aria-labelledby="analysisTitle">
      <div className="section-header">
        <h2 className="section-header-title" id="analysisTitle">
          Analysis
        </h2>
        <span className="section-header-hint">One song on its own, or two side by side</span>
      </div>
      {body}
    </section>
  )
}
