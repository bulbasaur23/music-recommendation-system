import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { useRecommendations } from '@/api/hooks'
import type { SongOut } from '@/api/types'
import { partsFromParam, partsToParam } from './parts'
import { SearchHero, type Status } from './SearchHero'
import { Switches } from './Switches'

const IDLE: Status = { title: 'Pick a song', text: 'Type a title or artist and choose a song from the list.' }

/** `/search`: find a song, then its closest matches below the first screen.
 *  The chosen song is in the address (`?song=`), so a reload or a shared link shows the same. */
export default function SearchPage() {
  const [params, setParams] = useSearchParams()
  const songId = Number(params.get('song')) || undefined
  const parts = partsFromParam(params.get('parts'))
  const partsParam = partsToParam(parts)
  const [picked, setPicked] = useState<SongOut>()
  const recs = useRecommendations(songId === undefined ? undefined : { trackId: songId }, {
    groups: partsParam === null ? undefined : parts,
  })

  function onParts(on: string[]) {
    setParams(
      (p) => {
        const next = partsToParam(on)
        if (next === null) p.delete('parts')
        else p.set('parts', next)
        return p
      },
      { replace: true }, // switching parts isn't a new page in the history
    )
  }

  function onPick(song: SongOut) {
    if (song.track_id === null) return // iTunes songs: analysed first (Task 4)
    setPicked(song)
    setParams((p) => {
      p.set('song', String(song.track_id))
      return p
    })
  }

  const named = picked?.track_id === songId ? picked : recs.data?.query
  const status: Status = named ? { title: `Matches for ${named.title} by ${named.artist}`, text: 'Closest first. Switch parts off to change what counts.' } : IDLE

  return (
    <main>
      <SearchHero status={status} onPick={onPick}>
        <Switches on={parts} onChange={onParts} />
      </SearchHero>
    </main>
  )
}
