import { useEffect } from 'react'
import { useLocation } from 'react-router'
import { useReducedMotion } from '@/site/useMediaQuery'
import { AnalysisSection } from './AnalysisSection'
import { FeaturesSection } from './FeaturesSection'
import { HeroSection } from './HeroSection'

/** Scrolls to `#features` / `#analysis` when the navbar sends us here from another page. */
function useHashScroll() {
  const { hash, key } = useLocation()
  const reduce = useReducedMotion()
  useEffect(() => {
    if (!hash) return
    const el = document.getElementById(decodeURIComponent(hash.slice(1)))
    el?.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
  }, [hash, key, reduce]) // key: clicking the same section link again is a new navigation
}

/** `/`: the hero, how it works, and the analysis example. */
export default function HeroPage() {
  useHashScroll()
  return (
    <main>
      <HeroSection />
      <FeaturesSection />
      <AnalysisSection />
    </main>
  )
}
