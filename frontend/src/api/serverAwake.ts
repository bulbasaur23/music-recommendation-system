import { createContext, useContext } from 'react'
import { ApiError } from './client'

/** Is the API up? The Azure API sleeps when nobody visits (Task 11) and takes 1–3 minutes
 *  to wake. `checking`: no answer yet (a warm server answers at once, so no message);
 *  `waking`: it answered "not ready" or not within a few seconds; `unreachable`: it hasn't
 *  woken after `wakeGiveUpMs`. */
export type ServerState = 'checking' | 'awake' | 'waking' | 'unreachable'

export type ServerAwake = {
  state: ServerState
  /** Resolves once the server is awake (at once if it is); rejects if it never wakes. */
  whenAwake: () => Promise<void>
  /** After giving up: start waiting again. */
  retry: () => void
  /** A request found the server asleep (or redeployed) after it was awake: wait again. */
  markAsleep: () => void
}

/** Tests shorten these. */
export const wakeTiming = { readyTimeoutMs: 3000, wakePollMs: 3000, wakeGiveUpMs: 6 * 60_000 }

const ALWAYS_AWAKE: ServerAwake = { state: 'awake', whenAwake: () => Promise.resolve(), retry: () => {}, markAsleep: () => {} }

/** An answer that means "the server isn't up right now": the API's own 503 `starting` (CLAP
 *  and the catalog still loading), no answer at all, or Azure's front door answering 502/503/504
 *  with a page that isn't ours. Never "busy" or "rate_limited": those servers are up. */
export function isSleepError(error: unknown): boolean {
  if (!(error instanceof ApiError)) return false
  if (error.code === 'starting') return true
  return error.code === 'network' && [0, 502, 503, 504].includes(error.status)
}

/** Send a request once the server is awake; if it turns out to be asleep after all, wait for
 *  it and send it once more. */
export async function callWhenAwake<T>(server: ServerAwake, call: () => Promise<T>): Promise<T> {
  await server.whenAwake()
  try {
    return await call()
  } catch (error) {
    if (!isSleepError(error)) throw error
    server.markAsleep()
    await server.whenAwake()
    return call()
  }
}

/** Without a provider (a test rendering one hook on its own), the server counts as awake. */
export const ServerAwakeContext = createContext<ServerAwake>(ALWAYS_AWAKE)

export function useServerAwake(): ServerAwake {
  return useContext(ServerAwakeContext)
}
