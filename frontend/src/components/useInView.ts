import { useEffect, useRef, useState } from 'react'
import { useReducedMotion } from '@/site/useMediaQuery'

/** `[ref, seen]`: `seen` turns true the first time the element's top passes 15% above the bottom
 *  of the screen, and stays. No ratio threshold: a list taller than the screen (a phone, or a page
 *  zoomed to 400%) could never be 30% visible.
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
      { threshold: 0, rootMargin: '0px 0px -15% 0px' },
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [seen, reduce, supported])
  return [ref, seen || reduce || !supported]
}
