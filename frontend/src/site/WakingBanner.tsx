import { useServerAwake } from '@/api/serverAwake'

/** Shown while the Azure API wakes from sleep (Task 11), or when it didn't wake. The live
 *  region stays on the page, so screen readers announce the message when it appears. */
export function WakingBanner() {
  const { state, retry } = useServerAwake()
  return (
    <div className="waking-banner" role="status" data-state={state}>
      {state === 'waking' && <p>Waking up the server. After a quiet spell this takes about 1–3 minutes.</p>}
      {state === 'unreachable' && (
        <>
          <p>The server didn't wake up. Try again in a few minutes.</p>
          <button type="button" onClick={retry}>
            Try again
          </button>
        </>
      )}
    </div>
  )
}
