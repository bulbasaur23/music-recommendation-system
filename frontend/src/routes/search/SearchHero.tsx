import { useQueryClient } from '@tanstack/react-query'
import { type FormEvent, type KeyboardEvent, type ReactNode, useEffect, useId, useRef, useState } from 'react'
import { ApiError } from '@/api/client'
import { searchOptions, useSearch } from '@/api/hooks'
import { useServerAwake } from '@/api/serverAwake'
import type { SongOut } from '@/api/types'
import { UploadButton } from '@/upload/UploadButton'
import { SongArt } from './SongArt'
import { useDebounced } from './useDebounced'

type Option = { song: SongOut; fromItunes: boolean }
/** `action`: one button beside the status line (stage 7: "Analyse this song"). */
export type Status = { title: string; text: string; action?: { label: string; onClick(): void } }

/** The first screen of /search: title, status card, the search bar with its list of songs
 *  found (an ARIA combobox), and whatever sits under the bar (the switches). */
type Upload = { onFile(file: File): void; busy: boolean; message?: string; onRefused?(): void }

/** `initialQuery`: text handed over from the home page's search box (`/search?q=`); the
 *  songs found for it open straight away. Read once, on arrival. */
export function SearchHero({
  status,
  onPick,
  upload,
  initialQuery,
  onClearChoice,
  listening = false,
  focusOnArrival = false,
  children,
}: {
  status: Status
  onPick(song: SongOut): void
  upload?: Upload
  initialQuery?: string
  /** Typing again: the page drops a song chosen but not yet analysed. */
  onClearChoice?(): void
  /** A song or file is being analysed: a band sweeps across the bar until the answer. */
  listening?: boolean
  /** Arrived from the home page's "Find a song": the box takes focus. */
  focusOnArrival?: boolean
  children?: ReactNode
}) {
  const [text, setText] = useState(initialQuery ?? '')
  const [open, setOpen] = useState(!!initialQuery)
  const [highlight, setHighlight] = useState<{ list: unknown; i: number }>({ list: undefined, i: -1 })
  const [hint, setHint] = useState('')
  const [waiting, setWaiting] = useState(false) // Search pressed before that text's results came
  const submits = useRef(0)
  // Text handed over from the home page: the visitor was typing, so the box takes focus
  // (and the list it opened closes on a click elsewhere, like any focused combobox).
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (initialQuery || focusOnArrival) input.current?.focus()
  }, [initialQuery, focusOnArrival])
  const client = useQueryClient()
  const { whenAwake } = useServerAwake()
  // The song written into the box on a pick: searching for that label would spend the shared
  // iTunes budget and its first hit could be a different song
  const [chosen, setChosen] = useState<{ label: string; song: SongOut } | null>(null)
  const showsChoice = chosen !== null && text === chosen.label
  const q = useDebounced(showsChoice ? '' : text)
  const search = useSearch(q)
  // The arrow-key highlight belongs to the list it was made on: new results start over
  const active = highlight.list === search.data ? highlight.i : -1
  const setActive = (next: number | ((i: number) => number)) =>
    setHighlight({ list: search.data, i: typeof next === 'function' ? next(active) : next })
  const listId = useId()

  const options: Option[] = search.data
    ? [...search.data.catalog.map((song) => ({ song, fromItunes: false })), ...search.data.itunes.map((song) => ({ song, fromItunes: true }))]
    : []
  const showList = open && options.length > 0 && q.trim().length >= 2
  const settled = search.isSuccess && !search.isFetching && !search.isPlaceholderData
  const nothing = settled && options.length === 0 && q.trim().length >= 2

  const optionId = (i: number) => `${listId}-${i}`

  function pick(option: Option | undefined) {
    if (!option?.song) return
    submits.current++ // a Search still waiting for its answer must not pick over this
    setWaiting(false)
    setOpen(false)
    setActive(-1)
    const label = `${option.song.title}, ${option.song.artist}`
    setText(label) // the box shows what was chosen
    setChosen({ label, song: option.song })
    onPick(option.song)
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      if (!options.length) return
      e.preventDefault()
      if (!showList) {
        setOpen(true)
        setActive(e.key === 'ArrowDown' ? 0 : options.length - 1)
        return
      }
      const step = e.key === 'ArrowDown' ? 1 : -1
      // Nothing highlighted yet: ↓ goes to the first song, ↑ to the last
      setActive((i) => (i < 0 ? (step > 0 ? 0 : options.length - 1) : (i + step + options.length) % options.length))
    } else if (e.key === 'Enter' && showList && active >= 0) {
      e.preventDefault()
      pick(options[active])
    } else if (e.key === 'Escape') {
      setOpen(false)
      setActive(-1)
    }
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    const typed = text.trim()
    if (showsChoice) onPick(chosen.song) // the box still shows the pick: the same song again
    else if (typed.length < 2) setHint('Type at least 2 characters of a title or artist.')
    else if (q.trim() === typed && settled) pick(options[0])
    else {
      // The results for this exact text haven't arrived yet: ask for them now, then pick
      const mine = ++submits.current
      setWaiting(true)
      try {
        await whenAwake() // Task 11: nothing goes out while the API wakes (the note says so)
        const found = await client.fetchQuery(searchOptions(typed))
        if (mine === submits.current) pick({ song: found.catalog[0] ?? found.itunes[0], fromItunes: !found.catalog.length } as Option)
      } catch {
        // the list's own query shows the error message
      } finally {
        if (mine === submits.current) setWaiting(false)
      }
    }
  }

  const message = search.isError
    ? search.error instanceof ApiError
      ? search.error.message
      : "We couldn't search just now. Try again in a minute."
    : waiting
      ? 'Searching…'
      : nothing
        ? `No songs found for “${q.trim()}”.`
        : (upload?.message ?? hint)

  return (
    <section className="seek-hero-section" aria-labelledby="searchTitle">
      <div className="seek-hero-inner">
        <div className="seek-header-block">
          <h1 className="seek-script-title" id="searchTitle">
            Which song should we start from?
          </h1>
          <div className="seek-status-wrap">
            <p className="seek-status" role="status">
              <strong>{status.title}</strong> {status.text}
            </p>
            {status.action && (
              <button
                type="button"
                className="seek-action"
                onClick={() => {
                  status.action?.onClick()
                  input.current?.focus() // the button goes away; focus stays in the search
                }}
              >
                {status.action.label}
              </button>
            )}
          </div>
        </div>

        <div className="seek-search-stage">
          <form className="seek-pill-bar" role="search" onSubmit={onSubmit} data-listening={listening ? 'true' : undefined}>
            {/* a playhead reading the file: moves only while an analysis runs */}
            <span className="seek-listen" aria-hidden="true" />
            <div className="seek-input-cluster">
              <input
                ref={input}
                className="seek-input"
                type="text"
                role="combobox"
                aria-label="Song title or artist"
                placeholder="Song title or artist"
                autoComplete="off"
                aria-autocomplete="list"
                aria-expanded={showList}
                aria-controls={listId}
                aria-activedescendant={showList && active >= 0 ? optionId(active) : undefined}
                value={text}
                onChange={(e) => {
                  submits.current++ // typing again cancels a pending Search
                  setWaiting(false)
                  setText(e.target.value)
                  onClearChoice?.()
                  setOpen(true)
                  setActive(-1)
                  setHint('')
                }}
                onKeyDown={onKeyDown}
                onBlur={() => setOpen(false)}
                onFocus={() => setOpen(true)}
              />
            </div>
            <div className="seek-actions-group">
              <button type="submit" className="seek-wide-btn" data-cursor="SEARCH">
                <span>Search</span>
              </button>
              {upload && (
                <UploadButton
                  onFile={(f) => {
                    setHint('') // a file that is sent replaces an earlier refusal
                    upload.onFile(f)
                  }}
                  busy={upload.busy}
                  onRefused={(m) => {
                    upload.onRefused?.() // ...and a refusal replaces an earlier upload error
                    setHint(m)
                  }}
                />
              )}
            </div>
          </form>

          <ul className="suggest-list" id={listId} role="listbox" aria-label="Songs found" hidden={!showList}>
            {options.map((o, i) => (
              <li
                key={`${o.fromItunes ? 'i' : 'c'}${o.song.itunes_track_id}`}
                id={optionId(i)}
                role="option"
                aria-selected={i === active}
                className="suggest-option"
                data-cursor="PICK"
                onMouseDown={(e) => e.preventDefault()} // keep focus in the box until the click
                onClick={() => pick(o)}
              >
                <SongArt song={o.song} />
                <span>
                  <span className="t">{o.song.title}</span>
                  <span className="a">{o.song.artist}</span>
                </span>
                <span className="g">{o.fromItunes ? 'From iTunes, not in the catalog yet' : (o.song.itunes_genre ?? '')}</span>
              </li>
            ))}
          </ul>
          <p className={`search-message${search.isError ? ' is-error' : ''}`} aria-live="polite">
            {message}
          </p>
          {children}
        </div>
      </div>
    </section>
  )
}
