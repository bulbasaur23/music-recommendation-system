import { useQuery, useQueryClient } from '@tanstack/react-query'
import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, apiGet } from './client'
import { isSleepError, type ServerAwake, ServerAwakeContext, type ServerState, wakeTiming } from './serverAwake'
import type { ReadyOut } from './types'

const NEVER_WOKE = "The server didn't wake up. Try again in a few minutes."

type Waiter = { resolve: () => void; reject: (error: ApiError) => void }

/** One readiness check for the whole app: asks /api/ready (with a short time-out) every few
 *  seconds until the server is ready, then stops. Searches, matches and the map wait for it;
 *  analyses and uploads wait in `whenAwake()`. If a request later finds the server asleep
 *  again (it sleeps after ~5 idle minutes, and a deploy restarts it), everything waits again. */
export function ServerAwakeProvider({ children }: { children: ReactNode }) {
  const [attempt, setAttempt] = useState(0)
  const [since, setSince] = useState(() => Date.now())
  const [gaveUp, setGaveUp] = useState(false)
  // A request failed as if the server were asleep: re-check before telling anyone. If the
  // re-check says ready, nothing changes (so a failing request can't make the site loop).
  const [suspect, setSuspect] = useState(false)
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
  const rechecking = suspect && !answered
  const state: ServerState = awake || rechecking ? 'awake' : gaveUp ? 'unreachable' : answered || attempt > 0 ? 'waking' : 'checking'

  // Give up after wakeGiveUpMs without a ready answer
  useEffect(() => {
    if (awake || gaveUp) return
    const id = setTimeout(() => setGaveUp(true), Math.max(0, since + wakeTiming.wakeGiveUpMs - Date.now()))
    return () => clearTimeout(id)
  }, [awake, gaveUp, since])

  // Analyses and uploads waiting for the server
  const waiters = useRef<Waiter[]>([])
  const awakeNow = useRef(awake)
  const gaveUpNow = useRef(gaveUp)
  useEffect(() => {
    awakeNow.current = awake
    if (awake) for (const w of waiters.current.splice(0)) w.resolve()
  }, [awake])
  useEffect(() => {
    gaveUpNow.current = gaveUp
    if (gaveUp) for (const w of waiters.current.splice(0)) w.reject(new ApiError(0, 'network', NEVER_WOKE))
  }, [gaveUp])

  const whenAwake = useCallback(() => {
    if (awakeNow.current) return Promise.resolve()
    // After giving up, fail at once (the note offers "Try again") instead of waiting forever
    if (gaveUpNow.current) return Promise.reject(new ApiError(0, 'network', NEVER_WOKE))
    return new Promise<void>((resolve, reject) => waiters.current.push({ resolve, reject }))
  }, [])
  const startWaiting = useCallback((suspected: boolean) => {
    setSuspect(suspected)
    gaveUpNow.current = false
    setGaveUp(false)
    setSince(Date.now())
    setAttempt((a) => a + 1) // a new readiness query: starts "waking", not "checking"
  }, [])
  const retry = useCallback(() => startWaiting(false), [startWaiting])
  const markAsleep = useCallback(() => {
    if (!awakeNow.current) return // already waiting
    awakeNow.current = false // at once: a request retried right after must wait
    startWaiting(true)
  }, [startWaiting])

  // Any query (search, matches, map) that finds the server asleep puts the site back to waiting
  const client = useQueryClient()
  useEffect(
    () =>
      client.getQueryCache().subscribe((event) => {
        if (event.type !== 'updated' || event.query.queryKey[0] === 'ready') return
        const action = event.action
        if ((action.type === 'error' || action.type === 'failed') && isSleepError(action.error)) markAsleep()
      }),
    [client, markAsleep],
  )

  const value = useMemo<ServerAwake>(() => ({ state, whenAwake, retry, markAsleep }), [state, whenAwake, retry, markAsleep])
  return <ServerAwakeContext.Provider value={value}>{children}</ServerAwakeContext.Provider>
}
