import { useEffect, useRef, useState } from 'react'
import { useReducedMotion } from '@/site/useMediaQuery'
import { INTRO, STEPS, type Step } from './steps'

const FADE_MS = 120

/** SEGUE, and the Search · Analyse · Recommend bar: hovering, focusing or tapping a step
 *  swaps the note above it. It never scrolls. */
export function HeroSection() {
  const reduce = useReducedMotion()
  const [active, setActive] = useState<Step['id'] | null>(null)
  const [shown, setShown] = useState<{ title: string; text: string }>(INTRO)
  const [fading, setFading] = useState(false)
  const title = useRef<HTMLHeadingElement>(null)
  const timer = useRef<number | undefined>(undefined)

  function show(step: Step) {
    if (step.id === active) return
    setActive(step.id)
    window.clearTimeout(timer.current)
    if (reduce) {
      setShown(step)
      setFading(false) // a fade started before reduced motion was turned on
      return
    }
    setFading(true)
    timer.current = window.setTimeout(() => {
      setShown(step)
      setFading(false)
    }, FADE_MS)
  }
  useEffect(() => () => window.clearTimeout(timer.current), [])

  // The title drifts a little as the page scrolls: one transform per frame at most
  useEffect(() => {
    const el = title.current
    if (reduce || !el) return
    let frame = 0
    let live = true
    const onScroll = () => {
      if (frame) return
      frame = requestAnimationFrame(() => {
        frame = 0
        if (live && window.scrollY < window.innerHeight) el.style.transform = `translate3d(0, ${window.scrollY * 0.12}px, 0)`
      })
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      // Reduced motion turned on (or the page left) mid-scroll: drop the queued frame
      // and put the title back where it belongs
      live = false
      cancelAnimationFrame(frame)
      window.removeEventListener('scroll', onScroll)
      el.style.transform = ''
    }
  }, [reduce])

  return (
    <section className="hero-section" id="hero">
      <div className="hero-main">
        <div className="hero-eyebrow">Recommendations from the audio itself</div>
        <div className="brand-title-wrap">
          <h1 className="brand-title" ref={title}>
            SEGUE
          </h1>
        </div>
        <div className="hero-subrow">
          <div className="pillar-live-note" role="status" style={{ opacity: fading && !reduce ? 0.4 : 1 }}>
            <strong>{shown.title}</strong>
            <span>{shown.text}</span>
          </div>
        </div>
      </div>

      <div className="hero-bottom-bar">
        <div className="tagline-bar" role="group" aria-label="Steps">
          {STEPS.map((step, i) => (
            <span key={step.id} className="tagline-step">
              {i > 0 && (
                <span className="dot" aria-hidden="true">
                  &bull;
                </span>
              )}
              <button
                type="button"
                className="word"
                data-cursor={String(i + 1).padStart(2, '0')}
                aria-pressed={active === step.id}
                onMouseEnter={() => show(step)}
                onFocus={() => show(step)}
                onClick={() => show(step)}
              >
                {step.label}
              </button>
            </span>
          ))}
        </div>
        <a href="#features" className="scroll-cue" data-cursor="SCROLL">
          <span>How it works</span>
          <span className="scroll-cue-line" aria-hidden="true" />
        </a>
      </div>
    </section>
  )
}
