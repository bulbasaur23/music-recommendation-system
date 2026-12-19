import { useState } from 'react'
import { useLocation, useSearchParams } from 'react-router'
import { ApiError } from '@/api/client'
import { useAnalyzeItunes, useRecommendations } from '@/api/hooks'
import type { SongOut } from '@/api/types'
import { PreviewPlayer } from '@/player/PreviewPlayer'
import { usePlayer } from '@/player/playerContext'
import { useReducedMotion } from '@/site/useMediaQuery'
import { Matches, type MatchesState } from './Matches'
import { partsFromParam, partsToParam } from './parts'
import { SearchHero, type Status } from './SearchHero'
import { Switches } from './Switches'

const IDLE: Status = { title: 'Pick a song', text: 'Type a title or artist and choose a song from the list.' }
const messageOf = (error: unknown) => (error instanceof ApiError ? error.message : 'Something went wrong. Try again in a minute.')

/** `/search`: find a song, then its closest matches below the first screen.
 *  The chosen song and the parts are in the address (`?song=`, `&parts=`), so a reload or
 *  a shared link shows the same. A song analysed but not stored can't go in the address. */
export default function SearchPage() {
  return (
    <PreviewPlayer>
      <SearchScreen />
    </PreviewPlayer>
  )
}

function SearchScreen() {
  const player = usePlayer()
  const [params, setParams] = useSearchParams()
  const reduce = useReducedMotion()
  const songId = Number(params.get('song')) || undefined
  const parts = partsFromParam(params.get('parts'))
  const partsParam = partsToParam(parts)
  const [picked, setPicked] = useState<SongOut>()
  const location = useLocation()
  // An analysed song that isn't stored has no id for the address, so it lives in this
  // history entry's state: Back returns to the previous song, Forward to the analysis.
  const analysis = (location.state as { analysis?: { id: string; song: SongOut } } | null)?.analysis
  const analyze = useAnalyzeItunes()
  const target = analysis ? { analysisId: analysis.id } : songId !== undefined ? { trackId: songId } : undefined
  const recs = useRecommendations(target, { groups: partsParam === null ? undefined : parts })

  const toResults = () => document.getElementById('results')?.scrollIntoView?.({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })

  function showSong(trackId: number) {
    if (trackId === songId && !analysis) {
      toResults() // already shown: no new step in the history
      return
    }
    setParams((p) => {
      p.set('song', String(trackId))
      return p
    })
    toResults()
  }

  function runAnalysis(song: SongOut) {
    analyze.mutate(song.itunes_track_id, {
      onSuccess(answer) {
        if (answer.track_id !== null) showSong(answer.track_id)
        else if (answer.analysis_id !== null) {
          const kept = { id: answer.analysis_id, song: answer.song ?? song }
          setParams(
            (p) => {
              p.delete('song')
              return p
            },
            { state: { analysis: kept } },
          )
          toResults()
        }
      },
    })
  }

  function onPick(song: SongOut) {
    player.stop() // the previous song's preview shouldn't keep playing
    setPicked(song)
    analyze.reset()
    if (song.track_id !== null) showSong(song.track_id)
    else runAnalysis(song)
  }

  function onParts(on: string[]) {
    setParams(
      (p) => {
        const next = partsToParam(on)
        if (next === null) p.delete('parts')
        else p.set('parts', next)
        return p
      },
      { replace: true, state: location.state }, // not a new page in the history; keeps an analysis
    )
  }

  const named = analysis?.song ?? (picked?.track_id === songId ? picked : recs.data?.query)
  let status: Status = IDLE
  if (analyze.isPending && picked) status = { title: `Analysing ${picked.title}`, text: 'This takes a few seconds. The server analyses one song at a time.' }
  else if (named && target) {
    status = {
      title: `Matches for ${named.title} by ${named.artist}`,
      text: analysis ? "This song isn't kept in the catalog, so this page's link can't be shared." : 'Closest first. Switch parts off to change what counts.',
    }
  } else if (target && recs.data) {
    status = { title: 'Matches for the chosen song', text: 'Closest first. Switch parts off to change what counts.' }
  }

  let matches: MatchesState = { kind: 'idle' }
  if (analyze.isPending) matches = { kind: 'loading', text: 'Analysing the song…' }
  else if (analyze.isError && picked) matches = { kind: 'error', text: messageOf(analyze.error), retry: () => runAnalysis(picked) }
  else if (recs.isError && analysis && recs.error instanceof ApiError && recs.error.code === 'expired') {
    const again = analysis.song
    matches = {
      kind: 'error',
      text: messageOf(recs.error),
      retryLabel: 'Analyse again',
      retry: () => {
        setPicked(again)
        runAnalysis(again)
      },
    }
  } else if (recs.isError) matches = { kind: 'error', text: messageOf(recs.error) }
  else if (recs.data) matches = { kind: 'ready', data: recs.data }
  else if (target) matches = { kind: 'loading', text: 'Finding the closest songs…' }

  return (
    <main>
      <SearchHero status={status} onPick={onPick}>
        <Switches on={parts} onChange={onParts} />
      </SearchHero>
      <Matches state={matches} on={parts} />
    </main>
  )
}
