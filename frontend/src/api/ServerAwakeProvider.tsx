import { useQuery } from '@tanstack/react-query'
import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, apiGet } from './client'
import { type ServerAwake, ServerAwakeContext, type ServerState, wakeTiming } from './serverAwake'
import type { ReadyOut } from './types'

const NEVER_WOKE = "The server didn't wake up. Try again in a few minutes."

type Waiter = { resolve: () => void; reject: (error: ApiError) => void }

/** One readiness check for the whole app: asks /api/ready (with a short time-out) every few
 *  seconds until the server is ready, then stops. Searches, matches and the map wait for it;
 *  analyses and uploads wait in `whenAwake()`. */
export function ServerAwakeProvider({ children }: { children: ReactNode }) {
  const [attempt, setAttempt] = useState(0)
  const [since, setSince] = useState(() => Date.now())
  const [gaveUp, setGaveUp] = useState(false)
  const ready = useQuery({
    queryKey: ['ready', attempt],
    queryFn: () => apiGet<ReadyOut>('/api/ready', undefined, { timeoutMs: wakeTiming.readyTimeoutMs }),
    retry: false,
    enabled: !gaveUp,
    staleTime: Infinity,
    refetchInterval: (query) => (query.state.data?.status === 'ready' ? false : wakeTiming.wakePollMs),
    refetchIntervalInBackground: true,
  })
  const awake = ready.data?.status === 'ready'
  const answered = ready.data !== undefined || ready.errorUpdateCount > 0
  const state: ServerState = awake ? 'awake' : gaveUp ? 'unreachable' : answered || attempt > 0 ? 'waking' : 'checking'

  // Give up after wakeGiveUpMs without a ready answer
  useEffect(() => {
    if (awake || gaveUp) return
    const id = setTimeout(() => setGaveUp(true), Math.max(0, since + wakeTiming.wakeGiveUpMs - Date.now()))
    return () => clearTimeout(id)
  }, [awake, gaveUp, since])

  // Analyses and uploads waiting for the server
  const waiters = useRef<Waiter[]>([])
  const awakeNow = useRef(awake)
  useEffect(() => {
    awakeNow.current = awake
    if (awake) for (const w of waiters.current.splice(0)) w.resolve()
  }, [awake])
  useEffect(() => {
    if (gaveUp) for (const w of waiters.current.splice(0)) w.reject(new ApiError(0, 'network', NEVER_WOKE))
  }, [gaveUp])

  const whenAwake = useCallback(
    () => (awakeNow.current ? Promise.resolve() : new Promise<void>((resolve, reject) => waiters.current.push({ resolve, reject }))),
    [],
  )
  const retry = useCallback(() => {
    setGaveUp(false)
    setSince(Date.now())
    setAttempt((a) => a + 1)
  }, [])

  const value = useMemo<ServerAwake>(() => ({ state, whenAwake, retry }), [state, whenAwake, retry])
  return <ServerAwakeContext.Provider value={value}>{children}</ServerAwakeContext.Provider>
}
