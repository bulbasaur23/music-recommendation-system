import { useEffect, useState } from 'react'
import type { RecommendationOut, RecommendationsOut } from '@/api/types'
import { MatchStaff } from '@/components/MatchStaff'
import { useReducedMotion } from '@/site/useMediaQuery'
import { MatchRow } from './MatchRow'

export type MatchesState =
  | { kind: 'idle' }
  | { kind: 'loading'; text: string }
  | { kind: 'error'; text: string; retry?: () => void; retryLabel?: string }
  | { kind: 'ready'; data: RecommendationsOut }

/** Below the first screen: the ten matches, closest first, revealed one after another. */
export function Matches({ state, on, onOpen }: { state: MatchesState; on: string[]; onOpen?: (match: RecommendationOut, rank: number) => void }) {
  const reduce = useReducedMotion()
  const ready = state.kind === 'ready'
  const [shown, setShown] = useState(false)
  useEffect(() => {
    if (!ready) return
    const id = requestAnimationFrame(() => setShown(true))
    return () => cancelAnimationFrame(id)
  }, [ready])

  return (
    <section className="recommendations-section paper" id="results" aria-labelledby="resultsTitle">
      <div className="recommendations-inner">
        <div className="recommendations-header">
          <div className="rec-head-text">
            <h2 className="recommendations-title" id="resultsTitle">
              Matches
            </h2>
            <p className="rec-sub">
              {state.kind === 'ready'
                ? 'Each score is a weighted average of the parts switched on; overall sound counts most. Even the best match rarely gets near 100%.'
                : 'Pick a song above to see the songs that sound most like it.'}
            </p>
          </div>
        </div>
        {state.kind === 'loading' && (
          <p className="empty-results" role="status">
            {state.text}
          </p>
        )}
        {state.kind === 'error' && (
          <div className="empty-results">
            <p role="alert">{state.text}</p>
            {state.retry && (
              <button type="button" className="filter-chip retry-button" onClick={state.retry}>
                {state.retryLabel ?? 'Try again'}
              </button>
            )}
          </div>
        )}
        {state.kind === 'ready' && state.data.results.length === 0 && <p className="empty-results">The catalog has no other songs to compare with yet.</p>}
        {state.kind === 'ready' && state.data.results.length > 0 && (
          <div className="rec-staff">
            <MatchStaff
              matches={state.data.results.map((m) => ({ title: m.song.title, artist: m.song.artist, score: m.score }))}
              label={`The ${state.data.results.length === 10 ? 'ten' : state.data.results.length} closest matches`}
              onPick={(i) => {
                const bar = document.getElementById(`match-${state.data.results[i].song.itunes_track_id}-bar`)
                bar?.focus({ preventScroll: true })
                bar?.scrollIntoView?.({ behavior: reduce ? 'auto' : 'smooth', block: 'center' })
              }}
            />
          </div>
        )}
        {state.kind === 'ready' && state.data.results.length > 0 && (
          <ol className="recommendations-list" aria-label="Matches, closest first">
            {state.data.results.map((m, i) => (
              <MatchRow key={m.song.itunes_track_id} match={m} rank={i} on={on} shown={reduce || shown} onOpen={onOpen && (() => onOpen(m, i))} />
            ))}
          </ol>
        )}
      </div>
    </section>
  )
}
