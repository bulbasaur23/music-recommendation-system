import { useEffect, useRef } from 'react'
import { createPortal } from 'react-dom'
import { useMap, useMapCatchUp } from '@/api/hooks'
import type { ProfileOut, SongOut } from '@/api/types'
import { PartBars } from '@/components/PartBars'
import { MAP_CAPTION } from '@/map/caption'
import { MiniMap } from '@/map/MiniMap'
import { pct, RANKS } from '@/routes/search/parts'
import { SongArt } from '@/routes/search/SongArt'
import { FactsTable } from './FactsTable'
import { PitchChart } from './PitchChart'
import { RadarChart } from './RadarChart'
import { SheetTabs } from './SheetTabs'
import { tabStops } from './tabStops'
import { WhyTheyMatch } from './WhyTheyMatch'

/** Your song and one of its matches, with what the analysis measured in both. */
export type SheetPair = {
  you: SongOut
  youProfile: ProfileOut
  match: SongOut
  matchProfile: ProfileOut
  score: number
  breakdown: Record<string, number>
  rank: number // 0 = closest match
  layout?: string | null // the map layout the two map points come from
  on?: string[] // the parts switched on (all six when left out)
  upload?: boolean // your song is an upload: never stored, so never on the map
}

/** Keep Tab and Shift+Tab inside the sheet (wrapping at the ends). */
function trapTab(e: KeyboardEvent) {
  const sheet = document.querySelector<HTMLElement>('.analysis-sheet')
  if (!sheet) return
  const items = tabStops(sheet)
  if (!items.length) return
  const first = items[0]
  const last = items[items.length - 1]
  const inside = sheet.contains(document.activeElement)
  if (e.shiftKey && (document.activeElement === first || !inside)) {
    e.preventDefault()
    last.focus()
  } else if (!e.shiftKey && (document.activeElement === last || !inside)) {
    e.preventDefault()
    first.focus()
  }
}

function PairMap({ you, match, layout, upload }: { you: SongOut; match: SongOut; layout?: string | null; upload?: boolean }) {
  const map = useMap()
  useMapCatchUp(layout)
  if (upload) return <p className="chart-note">Uploads aren't placed on the map, so only the match's place is known.</p>
  const missing = [you, match].filter((s) => !s.map)
  if (missing.length) return <p className="chart-note">{missing.map((s) => `${s.title} isn't on the map yet.`).join(' ')}</p>
  if (map.isPending) return <p className="chart-note">Loading the map…</p>
  if (!map.data) return <p className="chart-note">The map isn't available right now.</p>
  return (
    <>
      <MiniMap songs={map.data.songs} example={you.map!} matches={[match.map!]} label={`Song map: ${you.title} and ${match.title}`} />
      <p className="chart-note">{MAP_CAPTION}</p>
    </>
  )
}

function Song({ song, who }: { song: SongOut; who: 'you' | 'match' }) {
  return (
    <div className={`sheet-song ${who}`}>
      <SongArt song={song} className="sheet-art" />
      <div className="sheet-song-text">
        <span className="t">{song.title}</span>
        <span className="a">{song.artist}</span>
        {song.track_view_url ? (
          <a className="folio-tag" href={song.track_view_url} target="_blank" rel="noreferrer" aria-label={`Open ${song.title} in Apple Music`}>
            Open in Apple Music
          </a>
        ) : (
          <span className="folio-tag no-link">No Apple Music link</span>
        )}
      </div>
    </div>
  )
}

/** The comparison sheet: a dialog over the page (the page behind is blurred and can't be
 *  reached), from the right on wide screens and from the bottom on phones. Esc, the close
 *  button or a click outside shuts it; focus goes back to where it was. */
export function AnalysisSheet({ pair, onClose }: { pair: SheetPair; onClose(): void }) {
  const sheet = useRef<HTMLDivElement>(null)
  const close = useRef<HTMLButtonElement>(null)
  const closeSheet = useRef(onClose)
  useEffect(() => {
    closeSheet.current = onClose
  })
  const title = `${pair.you.title} and ${pair.match.title}`

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null
    const host = sheet.current?.parentElement // the portal's wrapper in <body>
    const made: Element[] = []
    for (const child of Array.from(document.body.children)) {
      if (child === host || child.hasAttribute('inert')) continue
      child.setAttribute('inert', '')
      made.push(child)
    }
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    close.current?.focus()
    // On the document, not the dialog: a click on text inside the sheet drops focus to <body>
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        closeSheet.current()
      } else if (e.key === 'Tab') trapTab(e)
    }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      for (const el of made) el.removeAttribute('inert')
      document.body.style.overflow = overflow
      if (opener?.isConnected) opener.focus()
    }
  }, [])

  const charts = { you: pair.youProfile, match: pair.matchProfile, youName: pair.you.title, matchName: pair.match.title }
  return createPortal(
    <div className="sheet-layer">
      <div className="sheet-backdrop" aria-hidden="true" onClick={onClose} />
      <div ref={sheet} className="analysis-sheet" role="dialog" aria-modal="true" aria-labelledby="sheet-title">
        <header className="sheet-header">
          <div className="sheet-heading">
            <span className="sheet-eyebrow">{RANKS[pair.rank] ?? 'Match'}</span>
            <h2 id="sheet-title" className="sheet-title">
              {title}
            </h2>
          </div>
          <button ref={close} type="button" className="sheet-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </header>
        <div className="sheet-pair">
          <Song song={pair.you} who="you" />
          <div className="sheet-score">
            <span className="big">{pct(pair.score)}</span>
            <span className="what">alike overall</span>
          </div>
          <Song song={pair.match} who="match" />
        </div>
        <SheetTabs
          label="Views"
          tabs={[
            { label: 'Why they match', render: () => <WhyTheyMatch pair={pair} /> },
            { label: 'Comparison', render: () => <RadarChart {...charts} /> },
            { label: 'Pitch profile', render: () => <PitchChart {...charts} /> },
            { label: 'Six parts', render: () => (
                <>
                  <PartBars breakdown={pair.breakdown} on={pair.on} />
                  <p className="chart-note">Scores below zero show as 0%.</p>
                </>
              ),
            },
            { label: 'Map', render: () => <PairMap you={pair.you} match={pair.match} layout={pair.layout} upload={pair.upload} /> },
            { label: 'Facts', render: () => <FactsTable {...charts} /> },
          ]}
        />
      </div>
    </div>,
    document.body,
  )
}
