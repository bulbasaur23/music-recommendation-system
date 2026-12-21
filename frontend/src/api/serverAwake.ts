import { createContext, useContext } from 'react'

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
}

/** Tests shorten these. */
export const wakeTiming = { readyTimeoutMs: 3000, wakePollMs: 3000, wakeGiveUpMs: 6 * 60_000 }

const ALWAYS_AWAKE: ServerAwake = { state: 'awake', whenAwake: () => Promise.resolve(), retry: () => {} }

/** Without a provider (a test rendering one hook on its own), the server counts as awake. */
export const ServerAwakeContext = createContext<ServerAwake>(ALWAYS_AWAKE)

export function useServerAwake(): ServerAwake {
  return useContext(ServerAwakeContext)
}
