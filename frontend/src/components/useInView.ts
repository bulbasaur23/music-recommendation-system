import { useEffect, useRef, useState } from 'react'
import { useReducedMotion } from '@/site/useMediaQuery'

/** `[ref, seen]`: `seen` turns true the first time the element is 30% on screen, and stays.
 *  Under reduced motion, or in a browser without IntersectionObserver, it is true at once
 *  (whatever waits for it shows its end state straight away). */
export function useInView<T extends Element>(): [React.RefObject<T | null>, boolean] {
  const ref = useRef<T>(null)
  const reduce = useReducedMotion()
  const supported = typeof IntersectionObserver !== 'undefined'
  const [seen, setSeen] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el || seen || reduce || !supported) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setSeen(true)
          observer.disconnect()
        }
      },
      { threshold: 0.3 },
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [seen, reduce, supported])
  return [ref, seen || reduce || !supported]
}
