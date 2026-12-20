import { useEffect } from 'react'
import { useLocation } from 'react-router'
import { usePlayhead } from '@/components/usePlayhead'
import { useReducedMotion } from '@/site/useMediaQuery'
import { Opening } from './Opening'
import { CatalogSection, Limits, MapSection, SixParts, Steps, UploadSection, WhySection } from './Sections'
import { useExample } from './useExample'

/** Scrolls to `#how` / `#why` when the navbar sends us here from another page. */
function useHashScroll() {
  const { hash, key } = useLocation()
  const reduce = useReducedMotion()
  useEffect(() => {
    if (!hash) return
    let id: string
    try {
      id = decodeURIComponent(hash.slice(1))
    } catch {
      return // malformed escape like #%E0: nothing to scroll to
    }
    const el = document.getElementById(id)
    if (!el) return
    const startY = window.scrollY
    el.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
    // A browser sometimes drops a smooth scroll started while the new page is still being
    // laid out (seen arriving from /search). If the page hasn't moved and the section is still
    // below the fold, jump there instead.
    const check = window.setTimeout(() => {
      if (window.scrollY === startY && el.getBoundingClientRect().top > window.innerHeight / 2)
        el.scrollIntoView({ behavior: 'auto', block: 'start' })
    }, 400)
    return () => window.clearTimeout(check)
  }, [hash, key, reduce]) // key: clicking the same section link again is a new navigation
}

/** `/`: the product working on a real example, then seven sections built from the same data. */
export default function HomePage() {
  useHashScroll()
  const ex = useExample()
  // One playhead for the page: the frame, the staff and "Why a match matches" show the same match
  const playhead = usePlayhead(ex.state === 'ready' ? ex.recs.results.length : 0)
  return (
    <main>
      <Opening ex={ex} playhead={playhead} />
      <div className="paper home-paper">
        <Steps ex={ex} />
        <SixParts ex={ex} />
        {/* while it plays, the explanation stays on the closest match: text that rewrites itself every
            2.5 s can't be read (WCAG 2.2.2); a pick or Pause hands it the match in the frame */}
        <WhySection ex={ex} index={playhead.playing ? 0 : playhead.index} />
        <MapSection ex={ex} />
        <CatalogSection ex={ex} />
        <UploadSection />
        <Limits />
      </div>
    </main>
  )
}
