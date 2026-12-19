import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { apiPost } from '@/api/client'
import type { PreviewOut, SongOut } from '@/api/types'
import { PlayerContext, usePlayer } from './playerContext'

/** One <audio> for the whole page, so only one preview plays at a time. Apple's preview links
 *  change over time: when one fails, the server is asked once for a fresh link
 *  (`POST /api/tracks/{id}/preview`); if there is none, the song is marked "no preview". */
export function PreviewPlayer({ children }: { children: ReactNode }) {
  const audio = useRef<HTMLAudioElement | null>(null)
  const fresh = useRef(new Map<number, string>())
  const refreshed = useRef(new Set<number>())
  const turn = useRef(0) // the latest click wins if an earlier one is still loading
  const [playing, setPlaying] = useState<number | null>(null)
  const [loading, setLoading] = useState<number | null>(null)
  const [dead, setDead] = useState<ReadonlySet<number>>(() => new Set())

  useEffect(() => {
    const turns = turn
    const el = document.createElement('audio')
    el.preload = 'none'
    const ended = () => setPlaying(null)
    el.addEventListener('ended', ended)
    el.addEventListener('error', ended) // a preview that breaks mid-play resets its button
    audio.current = el
    return () => {
      el.removeEventListener('ended', ended)
      el.removeEventListener('error', ended)
      turns.current++ // a refresh still on its way must not start playing after we've gone
      el.pause() // leaving the page stops the music
      audio.current = null
    }
  }, [])

  const toggle = useCallback(
    async (song: SongOut) => {
      const el = audio.current
      const id = song.itunes_track_id
      if (!el) return
      el.pause()
      if (playing === id) {
        setPlaying(null)
        return
      }
      const mine = ++turn.current
      setPlaying(null)
      setLoading(id)
      const start = async (url: string) => {
        el.src = url
        await el.play()
      }
      try {
        const url = fresh.current.get(id) ?? song.preview_url
        if (!url) throw new Error('no preview')
        await start(url)
      } catch (error) {
        if (mine !== turn.current) return // another click took over: not this song's fault
        if (error instanceof DOMException && error.name === 'AbortError') {
          setLoading(null) // interrupted, not broken
          return
        }
        let ok = false
        if (song.track_id !== null && !refreshed.current.has(id)) {
          refreshed.current.add(id)
          try {
            const answer = await apiPost<PreviewOut>(`/api/tracks/${song.track_id}/preview`)
            if (answer.preview_url && mine === turn.current) {
              fresh.current.set(id, answer.preview_url)
              await start(answer.preview_url)
              ok = true
            }
          } catch {
            // no fresh link either
          }
        }
        if (mine !== turn.current) return
        if (!ok) {
          setLoading(null)
          setDead((d) => new Set(d).add(id))
          return
        }
      }
      if (mine === turn.current) {
        setLoading(null)
        setPlaying(id)
      }
    },
    [playing],
  )

  const stop = useCallback(() => {
    turn.current++ // a play or refresh still on its way is dropped
    audio.current?.pause()
    setPlaying(null)
    setLoading(null)
  }, [])

  const value = useMemo(() => ({ playing, loading, dead, toggle, stop }), [playing, loading, dead, toggle, stop])
  return <PlayerContext value={value}>{children}</PlayerContext>
}

/** Play / pause one song's 30-second preview from Apple. */
export function PreviewButton({ song }: { song: SongOut }) {
  const player = usePlayer()
  const id = song.itunes_track_id
  const none = !song.preview_url || player.dead.has(id)
  const isPlaying = player.playing === id
  const label = none ? 'No preview' : player.loading === id ? 'Loading…' : isPlaying ? 'Pause preview' : 'Play preview'
  return (
    <button type="button" className="folio-tag preview-button" disabled={none} data-cursor="PLAY" onClick={() => player.toggle(song)}>
      {label}
    </button>
  )
}
