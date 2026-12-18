import { useRef, useState } from 'react'
import type { RecommendationOut } from '@/api/types'
import { PartBars } from '@/components/PartBars'
import { PreviewButton } from '@/player/PreviewPlayer'
import { liner, pct, RANKS } from './parts'
import { SongArt } from './SongArt'

/** One match: a bar (rank, artwork, title, score) whose sleeve slides out on hover or focus
 *  with the six part bars. A press that focuses the bar doesn't also close it. */
export function MatchRow({ match, rank, on, shown }: { match: RecommendationOut; rank: number; on: string[]; shown: boolean }) {
  const [open, setOpen] = useState(false)
  const pressing = useRef(false)
  const openedByPress = useRef(false)
  const { song, score, breakdown } = match
  const details = `match-${song.itunes_track_id}`
  const needle = -28 + Math.max(0, Math.min(1, score)) * 60
  return (
    <li className={`rec-row${shown ? ' in-view' : ''}${open ? ' pinned' : ''}`} style={{ transitionDelay: shown ? `${rank * 70}ms` : undefined }}>
      <span className="rec-index" aria-hidden="true">
        {String(rank + 1).padStart(2, '0')}.
      </span>
      <div
        className="rec-bar-group"
        onBlur={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node)) setOpen(false) // focus left the row
        }}
      >
        <button
          type="button"
          className="rec-primary-bar"
          aria-expanded={open}
          aria-controls={details}
          data-cursor="DETAILS"
          onPointerDown={() => (pressing.current = true)}
          onFocus={() => {
            openedByPress.current = pressing.current
            setOpen(true)
          }}
          onClick={() => {
            pressing.current = false
            if (openedByPress.current) openedByPress.current = false
            else setOpen((o) => !o)
          }}
          onKeyDown={(e) => {
            if (e.key === 'Escape') setOpen(false)
          }}
        >
          <span className="rec-bar-left">
            <SongArt song={song} className="rec-art" />
            <span className="rec-title-stack">
              <span className="rec-opus-tag">
                {RANKS[rank]}
                {song.itunes_genre ? `, ${song.itunes_genre}` : ''}
              </span>
              <span className="rec-main-title">{song.title}</span>
              <span className="rec-artist">{song.artist}</span>
            </span>
          </span>
          <span className="rec-bar-right">
            <span className="rec-tempo-pill rec-score">
              <span className="sr-only">Score </span>
              {pct(score)}
            </span>
            <span className="vu-dial" aria-hidden="true">
              <span className="vu-needle" style={{ transform: `rotate(${needle}deg)` }} />
            </span>
            <span className="vinyl-disc" aria-hidden="true" />
          </span>
        </button>
        <div className="rec-sleeve-slideout" id={details}>
          <div className="sleeve-vinyl-record" aria-hidden="true" />
          <div className="score-folio-sheet">
            <div className="folio-header">
              <span className="folio-eyebrow">Why it matched</span>
              <span className="folio-catalog-stamp">{pct(score)} overall</span>
            </div>
            <PartBars breakdown={breakdown} on={on} />
            <p className="folio-liner-notes">{liner(breakdown, on)}</p>
            <div className="folio-footer-tags">
              <PreviewButton song={song} />
              {song.track_view_url && (
                <a className="folio-tag" href={song.track_view_url} target="_blank" rel="noreferrer" data-cursor="APPLE">
                  Open in Apple Music
                </a>
              )}
            </div>
          </div>
        </div>
      </div>
    </li>
  )
}
