import { useEffect, useState } from 'react'

const current = () => (typeof window === 'undefined' ? 1 : window.devicePixelRatio || 1)

/**
 * The screen's pixel density, kept up to date. Moving the window to a sharper (or blurrier)
 * screen changes it without any resize, so a canvas sized only on resize would stay blurry.
 * A `(resolution: Ndppx)` media query stops matching exactly when the density changes; on
 * each change we read the new value and listen again at it.
 */
export function useDevicePixelRatio(): number {
  const [dpr, setDpr] = useState(current)
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return
    const query = window.matchMedia(`(resolution: ${dpr}dppx)`)
    const onChange = () => setDpr(current())
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [dpr])
  return dpr
}
