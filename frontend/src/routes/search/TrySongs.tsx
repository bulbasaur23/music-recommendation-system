import type { MapOut } from '@/api/types'

const HOW_MANY = 6

/** Before a song is picked: a few of the hero tour's songs (famous artists' top songs and
 *  songs charting now), in the map's own order, so the page isn't empty. */
export function TrySongs({ songs, onPick }: { songs: MapOut['songs'] | undefined; onPick(trackId: number): void }) {
  const picks = songs ? songs.id.flatMap((id, i) => (songs.tour[i] ? [{ id, title: songs.title[i], artist: songs.artist[i] }] : [])).slice(0, HOW_MANY) : []
  if (!picks.length) return null
  return (
    <div className="try-songs" role="group" aria-label="Songs to try">
      <span className="switch-label" aria-hidden="true">
        Songs to try:
      </span>
      {picks.map((s) => (
        <button key={s.id} type="button" className="filter-chip try-chip" data-cursor="PICK" onClick={() => onPick(s.id)}>
          {s.title} · {s.artist}
        </button>
      ))}
    </div>
  )
}
