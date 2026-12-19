import { createContext, use } from 'react'
import type { SongOut } from '@/api/types'

export type Player = {
  playing: number | null // itunes_track_id
  loading: number | null
  dead: ReadonlySet<number>
  toggle(song: SongOut): void
  /** Stop whatever is playing or loading (e.g. when another song is picked). */
  stop(): void
}
export const PlayerContext = createContext<Player | null>(null)

export function usePlayer(): Player {
  const player = use(PlayerContext)
  if (!player) throw new Error('needs a PreviewPlayer around it')
  return player
}
