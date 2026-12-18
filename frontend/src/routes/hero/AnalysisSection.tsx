import { useEffect, useRef, useState } from 'react'
import { useMap, useRecommendations } from '@/api/hooks'
import type { MapSongs, RecommendationOut, SongOut } from '@/api/types'
import { dotRadius, type Size, toCanvas } from '@/map/draw'
import { useDevicePixelRatio } from '@/map/useDevicePixelRatio'
import type { Theme } from '@/theme/palettes'
import { useTheme } from '@/theme/useTheme'
import { PART_NAMES, PARTS, pct, pickExample, RANKS } from './exampleSong'

type Point = { x: number; y: number }

/** The catalog faintly, the example and lines to its matches on top. */
function drawExample(ctx: CanvasRenderingContext2D, songs: MapSongs, example: Point, matches: Point[], theme: Theme, size: Size) {
  ctx.clearRect(0, 0, size.width, size.height)
  ctx.fillStyle = theme.sleeveMuted
  ctx.globalAlpha = 0.3
  const r = dotRadius(songs.id.length)
  ctx.beginPath()
  songs.id.forEach((_, i) => {
    const [x, y] = toCanvas(songs.x[i], songs.y[i], size)
    ctx.moveTo(x + r, y)
    ctx.arc(x, y, r, 0, Math.PI * 2)
  })
  ctx.fill()
  ctx.globalAlpha = 1
  const [ex, ey] = toCanvas(example.x, example.y, size)
  ctx.strokeStyle = theme.sleeveInk
  ctx.lineWidth = 1.2
  for (const m of matches) {
    const [x, y] = toCanvas(m.x, m.y, size)
    ctx.beginPath()
    ctx.moveTo(ex, ey)
    ctx.lineTo(x, y)
    ctx.stroke()
    ctx.fillStyle = theme.chartMatch
    ctx.beginPath()
    ctx.arc(x, y, 4, 0, Math.PI * 2)
    ctx.fill()
  }
  ctx.fillStyle = theme.chartYou
  ctx.strokeStyle = theme.sleevePaper
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.arc(ex, ey, 6.5, 0, Math.PI * 2)
  ctx.fill()
  ctx.stroke()
}

function MiniMap({ songs, example, matches, label }: { songs: MapSongs; example: Point; matches: Point[]; label: string }) {
  const { theme } = useTheme()
  const canvas = useRef<HTMLCanvasElement>(null)
  const [size, setSize] = useState<Size>({ width: 400, height: 300 })
  const dpr = useDevicePixelRatio()
  useEffect(() => {
    const el = canvas.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(([entry]) => {
      const width = Math.round(entry.contentRect.width)
      if (width > 0) setSize({ width, height: Math.round((width * 3) / 4) })
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [])
  useEffect(() => {
    const el = canvas.current
    const ctx = el?.getContext('2d')
    if (!el || !ctx) return
    el.width = Math.round(size.width * dpr)
    el.height = Math.round(size.height * dpr)
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    drawExample(ctx, songs, example, matches, theme, size)
  }, [songs, example, matches, theme, size, dpr])
  return <canvas className="mini-map" ref={canvas} role="img" aria-label={label} />
}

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

function PartBars({ match }: { match: RecommendationOut }) {
  const [grown, setGrown] = useState(false)
  useEffect(() => {
    const id = requestAnimationFrame(() => setGrown(true)) // let the bars grow in from zero
    return () => cancelAnimationFrame(id)
  }, [])
  return (
    <ul className="part-bars" aria-label="Similarity in each part">
      {PARTS.map((g) => {
        const v = match.breakdown[g] ?? 0
        return (
          <li key={g}>
            <span>{PART_NAMES[g]}</span>
            <span className="track" aria-hidden="true">
              <span className="fill" style={{ transform: `scaleX(${grown ? Math.min(1, Math.max(0, v)) : 0})` }} />
            </span>
            <span className="pct">{pct(v)}</span>
          </li>
        )
      })}
    </ul>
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
  const songs = map.data?.songs
  const exampleId = songs ? pickExample(songs) : undefined
  const recs = useRecommendations(exampleId === undefined ? undefined : { trackId: exampleId }, { k: 3, touch: false })

  let body: React.ReactNode
  if (map.isError || recs.isError) body = <Message>The example isn't available right now.</Message>
  else if (map.isPending || (exampleId !== undefined && recs.isPending)) body = <Message busy>Loading the example…</Message>
  else if (!songs || exampleId === undefined || !recs.data?.results.length) body = <Message>No example to show yet.</Message>
  else {
    const i = songs.id.indexOf(exampleId)
    const example: SongOut = {
      track_id: exampleId,
      itunes_track_id: 0,
      title: songs.title[i],
      artist: songs.artist[i],
      album: null,
      itunes_genre: songs.itunes_genre[i],
      artwork_url: songs.artwork_url[i],
      preview_url: null,
      track_view_url: null,
      map: { x: songs.x[i], y: songs.y[i] },
    }
    const matches = recs.data.results
    const closest = matches[0]
    const placed = matches.flatMap((m) => (m.song.map ? [m.song.map] : []))
    body = (
      <div className="analysis-grid">
        <article className="analysis-card">
          <h3>One song</h3>
          <p className="card-lede">What the analysis found in a single song, and where it sits among the rest of the catalog.</p>
          <div className="picked-row">
            <Picked song={example} mark="A" />
          </div>
          <MiniMap songs={songs} example={example.map!} matches={placed} label={`Song map: ${example.title} and its three closest matches`} />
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
          <PartBars match={closest} />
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
