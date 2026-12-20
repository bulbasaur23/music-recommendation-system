import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'
import { useReducedMotion } from '@/site/useMediaQuery'

/** Tests can shorten the step, like `timing` in api/hooks.ts. */
export const playheadTiming = { stepMs: 2500 }

const subscribeVisibility = (onChange: () => void) => {
  document.addEventListener('visibilitychange', onChange)
  return () => document.removeEventListener('visibilitychange', onChange)
}
const useTabHidden = () =>
  useSyncExternalStore(subscribeVisibility, () => document.visibilityState === 'hidden', () => false)

/** Steps through `count` matches, one every `stepMs`, wrapping at the end.
 *  Starts paused under reduced motion; `select` pauses on a match; nothing moves while
 *  the tab is hidden; a new `count` starts again at the closest match. */
export function usePlayhead(count: number, { stepMs = playheadTiming.stepMs }: { stepMs?: number } = {}) {
  const reduce = useReducedMotion()
  const hidden = useTabHidden()
  const [paused, setPaused] = useState(reduce)
  const [pos, setPos] = useState({ count, index: 0 })
  const index = pos.count === count ? pos.index : 0
  const playing = !paused && count > 0
  // Reduced motion switched on while the page is open: stop, and stay stopped until Play
  const [wasReduced, setWasReduced] = useState(reduce)
  if (reduce !== wasReduced) {
    setWasReduced(reduce)
    if (reduce) setPaused(true)
  }

  useEffect(() => {
    if (!playing || hidden || count < 2) return
    const id = window.setInterval(() => {
      setPos((p) => ({ count, index: ((p.count === count ? p.index : 0) + 1) % count }))
    }, stepMs)
    return () => window.clearInterval(id)
  }, [playing, hidden, count, stepMs])

  const play = useCallback(() => setPaused(false), [])
  const pause = useCallback(() => setPaused(true), [])
  const select = useCallback(
    (i: number) => {
      setPaused(true)
      setPos({ count, index: Math.min(Math.max(i, 0), Math.max(count - 1, 0)) })
    },
    [count],
  )
  return { index, playing, play, pause, select }
}

/** What `usePlayhead` hands to the parts of a page that share one playhead. */
export type Playhead = ReturnType<typeof usePlayhead>
