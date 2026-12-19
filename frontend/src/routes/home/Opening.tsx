import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { MatchStaff } from '@/components/MatchStaff'
import { usePlayhead } from '@/components/usePlayhead'
import { PART_NAMES, PARTS, pct, RANKS } from '@/routes/search/parts'
import { SongArt } from '@/routes/search/SongArt'
import { explain } from '@/sheet/explain'
import { howMany, type Example } from './useExample'

type Ready = Extract<Example, { state: 'ready' }>

const NOTE: Record<Exclude<Example['state'], 'ready'>, string> = {
  loading: 'Loading the example…',
  error: "The example isn't available right now.",
  empty: 'No songs in the catalog yet.',
  'no-matches': 'No example to show yet.',
}

/** The strongest part of a pair, as "Most alike in dynamics." plus its simple line. */
function strongest(ex: Ready, i: number): { name: string; simple?: string } {
  const m = ex.recs.results[i]
  if (ex.recs.query_profile && m.profile) {
    const top = explain({ you: ex.recs.query_profile, match: m.profile, breakdown: m.breakdown, youName: ex.you.title, matchName: m.song.title }, PARTS).alike[0]
    if (top) return { name: top.name, simple: top.simple }
  }
  const part = PARTS.reduce((a, b) => ((m.breakdown[b] ?? -1) > (m.breakdown[a] ?? -1) ? b : a))
  return { name: PART_NAMES[part] }
}

/** The example: one match at a time in a frame, all of them on the staff below. */
function Frame({ ex }: { ex: Ready }) {
  const matches = ex.recs.results
  const { index, playing, play, pause, select } = usePlayhead(matches.length)
  const m = matches[index]
  const top = strongest(ex, index)
  return (
    <div className="home-work paper">
      <p className="home-work-for">
        Matches for <strong>{ex.you.title}</strong>, {ex.you.artist}
      </p>
      <section className="home-frame" aria-label="Example match">
        <SongArt song={m.song} className="home-frame-art" />
        <div className="home-frame-text">
          <span className="home-frame-rank">{RANKS[index] ?? `Match ${index + 1}`}</span>
          <h2 className="home-frame-title">{m.song.title}</h2>
          <span className="home-frame-artist">{m.song.artist}</span>
          <p className="home-frame-why">
            <strong>Most alike in {top.name.toLowerCase()}.</strong> {top.simple}
          </p>
        </div>
        <p className="home-frame-score">
          <span className="home-score">{pct(m.score)}</span> alike
        </p>
      </section>
      <div className="home-staff-row">
        <MatchStaff
          matches={matches.map((r) => ({ title: r.song.title, artist: r.song.artist, score: r.score }))}
          label={`The ${howMany(matches.length)} closest matches for ${ex.you.title}`}
          active={index}
          onPick={select}
        />
        <button type="button" className="home-play" onClick={playing ? pause : play}>
          {playing ? 'Pause' : 'Play'}
        </button>
      </div>
    </div>
  )
}

/** Section 1: what Segue does, the search box, and the product working on a real example. */
export function Opening({ ex }: { ex: Example }) {
  const navigate = useNavigate()
  const [text, setText] = useState('')
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const q = text.trim()
    navigate(q ? `/search?${new URLSearchParams({ q })}` : '/search')
  }
  return (
    <section className="home-opening" id="opening" aria-labelledby="openingTitle">
      <div className="home-opening-text">
        <h1 id="openingTitle" className="home-title">
          Find songs that sound alike.
        </h1>
        <p className="home-lead">Search a song or upload a file. Segue measures how it sounds and finds the ten closest songs in the catalog.</p>
        <form role="search" className="home-search" onSubmit={submit}>
          <input
            type="search"
            className="home-search-input"
            aria-label="Song title or artist"
            placeholder="Song title or artist"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <button type="submit" className="home-search-go">
            Search
          </button>
        </form>
      </div>
      {ex.state === 'ready' ? (
        <Frame ex={ex} />
      ) : (
        <p className="home-work-note" role={ex.state === 'loading' ? 'status' : undefined}>
          {NOTE[ex.state]}
        </p>
      )}
    </section>
  )
}
