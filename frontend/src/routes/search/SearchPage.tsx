import { useEffect, useRef, useState } from 'react'
import { useLocation, useSearchParams } from 'react-router'
import { ApiError } from '@/api/client'
import { messageFor } from '@/api/errors'
import { useAnalyzeItunes, useAnalyzeUpload, useMap, useRecommendations } from '@/api/hooks'
import type { RecommendationOut, SongOut } from '@/api/types'
import { AnalysisSheet, type SheetPair } from '@/sheet/AnalysisSheet'
import { useReducedMotion } from '@/site/useMediaQuery'
import { Matches, type MatchesState } from './Matches'
import { partsFromParam, partsToParam } from './parts'
import { searchLine } from './scope'
import { SearchHero, type Status } from './SearchHero'
import { Switches } from './Switches'
import { TrySongs } from './TrySongs'

/** Before a song is picked: what can be searched, with the catalog's size once the map says. */
const idle = (total: number | undefined): Status => ({ title: 'Pick a song', text: searchLine(total) })
/** Stands in when a shared link's song can't be named (missing from the search index). */
const UNNAMED: SongOut = { track_id: null, itunes_track_id: 0, title: 'The chosen song', artist: '', album: null, itunes_genre: null, artwork_url: null, preview_url: null, track_view_url: null, map: null }
const UPLOAD_KEPT = "Your upload isn't kept, so this page's link can't be shared."
/** An uploaded file shown as a song: its name without the extension, "Your upload". */
const songOfFile = (file: File): SongOut => ({ ...UNNAMED, title: file.name.replace(/\.[^.]+$/, '') || file.name, artist: 'Your upload' })

/** `/search`: find a song, then its closest matches below the first screen.
 *  The chosen song and the parts are in the address (`?song=`, `&parts=`), so a reload or
 *  a shared link shows the same. A song analysed but not stored can't go in the address. */
export default function SearchPage() {
  const [params, setParams] = useSearchParams()
  // Text handed over from the home page (?q=): kept for the search box, then taken out of the
  // address (replaced, not a new history step) so a reload or a shared link doesn't search again.
  const [initialQuery] = useState(() => params.get('q')?.trim() || undefined)
  const handedOver = params.has('q')
  const reduce = useReducedMotion()
  const songId = Number(params.get('song')) || undefined
  const parts = partsFromParam(params.get('parts'))
  const partsParam = partsToParam(parts)
  const [picked, setPicked] = useState<SongOut>()
  // Stage 7: a song picked that isn't in the catalog waits for "Analyse this song"
  const [pending, setPending] = useState<SongOut | null>(null)
  // Each pick or new typing starts over: an analysis answer from before must not move the page
  const pickRun = useRef(0)
  const location = useLocation()
  // An analysed song that isn't stored has no id for the address, so it lives in this
  // history entry's state: Back returns to the previous song, Forward to the analysis.
  // Stage 7: the home page's "Find a song" link says to put focus in the box
  const [focusOnArrival] = useState(() => (location.state as { focusSearch?: boolean } | null)?.focusSearch === true)
  const analysis = (location.state as { analysis?: { id: string; song: SongOut; upload?: boolean } } | null)?.analysis
  const analyze = useAnalyzeItunes()
  const upload = useAnalyzeUpload()
  const map = useMap() // the catalog's size, and songs to try
  // The open sheet belongs to the address it was opened at: Back or a link closes it
  const [sheet, setSheet] = useState<{ pair: SheetPair; at: string } | null>(null)
  if (sheet && sheet.at !== location.key) setSheet(null) // left its page: gone for good
  const target = analysis ? { analysisId: analysis.id } : songId !== undefined ? { trackId: songId } : undefined
  const recs = useRecommendations(target, { groups: partsParam === null ? undefined : parts })

  // An analysis belongs to the song chosen when it started. When the chosen song changes
  // (Back, Forward, a link), forget it: a late answer must not move the page, and an old
  // error must not hide this song's matches. Switching parts keeps the same song.
  const { reset: resetAnalysis } = analyze
  const { reset: resetUpload } = upload
  const chosen = analysis ? `a:${analysis.id}` : `s:${songId ?? ''}`
  // Back, Forward or a link changed the song shown: a song waiting to be analysed goes too
  const [pendingFor, setPendingFor] = useState(chosen)
  if (pendingFor !== chosen) {
    setPendingFor(chosen)
    if (pending) setPending(null)
  }
  useEffect(() => {
    resetAnalysis()
    resetUpload()
  }, [chosen, resetAnalysis, resetUpload])

  const scrollToResults = () => document.getElementById('results')?.scrollIntoView?.({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
  // Scroll once the chosen song's matches (or its error) are on the page: started while
  // they load, the page is still short and changing, and the browser stops short of them.
  const scrollFor = useRef<string | null>(null)
  const toResults = (key: string) => {
    scrollFor.current = key
  }
  const settled = (!!recs.data && !recs.isPlaceholderData) || recs.isError
  const keptState = location.state
  useEffect(() => {
    if (!handedOver) return
    setParams(
      (p) => {
        const next = new URLSearchParams(p)
        next.delete('q')
        return next
      },
      { replace: true, state: keptState },
    )
  }, [handedOver, setParams, keptState])
  useEffect(() => {
    if (scrollFor.current === null || scrollFor.current !== chosen || !settled) return
    scrollFor.current = null
    document.getElementById('results')?.scrollIntoView?.({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
  }, [chosen, settled, reduce])

  function showSong(trackId: number) {
    if (trackId === songId && !analysis) {
      scrollToResults() // already shown: no new step in the history
      return
    }
    setParams((p) => {
      p.set('song', String(trackId))
      return p
    })
    toResults(`s:${trackId}`)
  }

  /** Show an analysis that isn't stored: it has no id for the address, so it goes in this
   *  history entry's state. */
  function showAnalysis(kept: { id: string; song: SongOut; upload?: boolean }) {
    setParams(
      (p) => {
        p.delete('song')
        return p
      },
      { state: { analysis: kept } },
    )
    toResults(`a:${kept.id}`)
  }

  function runAnalysis(song: SongOut) {
    const run = pickRun.current
    analyze.mutate(song.itunes_track_id, {
      onSuccess(answer) {
        if (run !== pickRun.current) return // typed again or picked another song meanwhile
        if (answer.track_id !== null) showSong(answer.track_id)
        else if (answer.analysis_id !== null) showAnalysis({ id: answer.analysis_id, song: answer.song ?? song })
      },
    })
  }

  function onUpload(file: File) {
    dropPending()
    analyze.reset()
    upload.mutate(file, {
      onSuccess(answer) {
        if (answer.analysis_id !== null) showAnalysis({ id: answer.analysis_id, song: songOfFile(file), upload: true })
      },
    })
  }

  function onPick(song: SongOut) {
    pickRun.current++
    setPicked(song)
    analyze.reset()
    upload.reset()
    if (song.track_id !== null) {
      setPending(null)
      showSong(song.track_id)
    } else setPending(song) // analysing takes seconds and uses the server: the visitor says when
  }

  /** Another way of choosing (songs to try, an upload, Back/Forward): a song waiting for
   *  "Analyse this song" is no longer the subject. */
  function dropPending() {
    if (!pending) return
    pickRun.current++
    setPending(null)
  }

  /** Typing again: a song chosen but not analysed (or still being analysed) is dropped. */
  function onClearChoice() {
    if (!pending && !analyze.isPending) return
    pickRun.current++
    setPending(null)
    setPicked(undefined)
    analyze.reset()
  }

  function analysePending() {
    if (!pending) return
    const song = pending
    setPending(null)
    runAnalysis(song)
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
  let status: Status = idle(map.data?.total)
  if (upload.isPending) status = { title: 'Listening… analysing your file.', text: 'This takes a few seconds. The file is deleted on the server once it is analysed.' }
  else if (pending) {
    status = {
      title: `${pending.title} isn't in the catalog yet.`,
      text: 'Segue measures it first, then finds its closest songs.',
      action: { label: 'Analyse this song (about 10 s)', onClick: analysePending },
    }
  } else if (analyze.isPending && picked) status = { title: `Listening… analysing ${picked.title}.`, text: 'This takes a few seconds. The server analyses one song at a time.' }
  else if (named && target && analysis?.upload) status = { title: `Matches for ${named.title}`, text: UPLOAD_KEPT }
  else if (named && target) {
    status = {
      title: `Matches for ${named.title} by ${named.artist}`,
      text: analysis ? "This song isn't kept in the catalog, so this page's link can't be shared." : 'Closest first. Switch parts off to change what counts.',
    }
  } else if (target && recs.data) {
    status = { title: 'Matches for the chosen song', text: 'Closest first. Switch parts off to change what counts.' }
  }

  function openSheet(m: RecommendationOut, rank: number) {
    const youProfile = recs.data?.query_profile
    if (!youProfile || !m.profile) return // an older server without measurements
    const you = named ?? UNNAMED
    setSheet({ pair: { you, youProfile, match: m.song, matchProfile: m.profile, score: m.score, breakdown: m.breakdown, rank, layout: recs.data?.map_computed_at, on: parts, upload: analysis?.upload }, at: location.key })
  }

  let matches: MatchesState = { kind: 'idle' }
  if (upload.isPending) matches = { kind: 'loading', text: 'Analysing your file…' }
  else if (analyze.isPending) matches = { kind: 'loading', text: 'Analysing the song…' }
  else if (analyze.isError && picked) matches = { kind: 'error', text: messageFor(analyze.error, 'song'), retry: () => runAnalysis(picked) }
  else if (recs.isError && analysis?.upload) matches = { kind: 'error', text: messageFor(recs.error, 'upload') } // no file to send again
  else if (recs.isError && analysis && recs.error instanceof ApiError && recs.error.code === 'expired') {
    const again = analysis.song
    matches = {
      kind: 'error',
      text: messageFor(recs.error, 'song'),
      retryLabel: 'Analyse again',
      retry: () => {
        setPicked(again)
        runAnalysis(again)
      },
    }
  } else if (recs.isError) matches = { kind: 'error', text: messageFor(recs.error, 'song') }
  else if (recs.data) matches = { kind: 'ready', data: recs.data }
  else if (target) matches = { kind: 'loading', text: 'Finding the closest songs…' }

  return (
    <main>
      <SearchHero status={status} onPick={onPick} onClearChoice={onClearChoice} listening={upload.isPending || analyze.isPending} focusOnArrival={focusOnArrival} initialQuery={initialQuery} upload={{ onFile: onUpload, busy: upload.isPending, message: upload.isError ? messageFor(upload.error, 'upload') : undefined, onRefused: () => upload.reset() }}>
        <Switches on={parts} onChange={onParts} />
        {!target && !analyze.isPending && !upload.isPending && <TrySongs songs={map.data?.songs} onPick={(id) => (dropPending(), showSong(id))} />}
      </SearchHero>
      <Matches state={matches} on={parts} onOpen={openSheet} />
      {sheet && sheet.at === location.key && <AnalysisSheet pair={sheet.pair} onClose={() => setSheet(null)} />}
    </main>
  )
}
