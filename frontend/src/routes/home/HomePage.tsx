import { usePlayhead } from '@/components/usePlayhead'
import { useHashScroll } from '@/site/useHashScroll'
import { Opening } from './Opening'
import { CatalogSection, Limits, MapSection, SixParts, Steps, UploadSection, WhySection } from './Sections'
import { useExample } from './useExample'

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
