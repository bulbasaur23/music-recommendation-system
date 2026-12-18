import type { SongOut } from '@/api/types'

/** Apple's artwork, or a note when there is none. */
export function SongArt({ song, className = '' }: { song: SongOut; className?: string }) {
  return song.artwork_url ? (
    <img className={className} src={song.artwork_url} alt="" loading="lazy" width={60} height={60} />
  ) : (
    <span className={`art-fallback ${className}`} aria-hidden="true">
      ♪
    </span>
  )
}
