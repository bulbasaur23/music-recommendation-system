import { useEffect, useRef, useState } from 'react'
import { useReducedMotion } from '@/site/useMediaQuery'
import { FEATURES, type Feature } from './features'

const CLEFS = ['𝄞', '𝄢', '𝄡']
const MELODIES: [string, [number, number][]][] = [
  ['M 18 23 Q 65 6, 112 17 T 210 11 T 320 17', [[48, 17], [112, 17], [185, 11], [268, 23]]],
  ['M 16 29 L 82 11 L 154 23 L 232 5 L 318 17', [[82, 11], [154, 23], [232, 5], [318, 17]]],
  ['M 14 23 C 70 4, 130 30, 190 17 C 240 6, 285 24, 326 11', [[62, 11], [142, 23], [222, 11], [306, 11]]],
]

function FeatureCard({ feature, index, revealed }: { feature: Feature; index: number; revealed: boolean }) {
  const [open, setOpen] = useState(false)
  const pressing = useRef(false)
  const openedByPress = useRef(false)
  const n = String(index + 1).padStart(2, '0')
  const side = index % 2 === 0 ? 'row-left' : 'row-right'
  const [path, notes] = MELODIES[index % 3]
  const sleeveId = `feature-${n}-details`
  const dial = (
    <div className="vu-dial" aria-hidden="true" key="dial">
      <span className="vu-needle" />
    </div>
  )
  const disc = <div className="vinyl-disc" aria-hidden="true" key="disc" />
  const number = (
    <div className="feature-number-col" key="number">
      <span className="feature-number" aria-hidden="true">
        {n}
      </span>
      <span className="feature-pillar-tag">{feature.tag}</span>
    </div>
  )
  const group = (
    <div className="interactive-box-group" key="group">
      <div className="primary-box">
        <span className="vintage-clef-watermark" aria-hidden="true">
          {CLEFS[index % 3]}
        </span>
        <div className="primary-box-top">
          <div className="opus-meta">
            <span className="opus-code">{feature.code}</span>
            <span className="opus-sub">{feature.sub}</span>
          </div>
          <div className="vintage-vu-cluster">{side === 'row-left' ? [dial, disc] : [disc, dial]}</div>
        </div>
        <div className="feature-label-row">
          <h3 className="feature-label">
            <button
              type="button"
              className="feature-label-button"
              aria-expanded={open}
              aria-controls={sleeveId}
              onPointerDown={() => (pressing.current = true)}
              onFocus={() => {
                openedByPress.current = pressing.current // a press focuses, then clicks: don't undo it
                setOpen(true)
              }}
              onBlur={() => setOpen(false)}
              onClick={() => {
                pressing.current = false
                if (openedByPress.current) openedByPress.current = false
                else setOpen((o) => !o)
              }}
              onKeyDown={(e) => {
                if (e.key === 'Escape') setOpen(false)
              }}
            >
              {feature.label}
            </button>
          </h3>
          <span className="tempo-pill">{feature.pill}</span>
        </div>
      </div>
      <div className="musical-sleeve-slideout" id={sleeveId}>
        <div className="sleeve-vinyl-record" aria-hidden="true" />
        <div className="score-folio-sheet">
          <div className="folio-header">
            <div className="folio-title-group">
              <span className="folio-eyebrow">{feature.eyebrow}</span>
              <span className="folio-subtitle">{feature.subtitle}</span>
            </div>
            <span className="folio-catalog-stamp">{feature.stamp}</span>
          </div>
          <div className="folio-staff-strip" aria-hidden="true">
            <svg className="staff-svg" viewBox="0 0 340 34">
              {[5, 11, 17, 23, 29].map((y) => (
                <line key={y} className="staff-line" x1="0" y1={y} x2="340" y2={y} />
              ))}
              <path className="staff-melody-path" d={path} />
              {notes.map(([x, y]) => (
                <circle key={x} className="staff-note" cx={x} cy={y} r="3.5" />
              ))}
            </svg>
          </div>
          <p className="folio-liner-notes">{feature.liner}</p>
          <div className="folio-footer-tags">
            {feature.tags.map((t) => (
              <span key={t} className="folio-tag">
                {t}
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
  return (
    <article
      role="listitem"
      className={`feature-row ${side}${revealed ? ' in-view' : ''}${open ? ' open' : ''}`}
      id={`feature-${n}`}
      data-cursor={feature.tag.toUpperCase()}
      data-index={index}
    >
      {side === 'row-left' ? [number, group] : [group, number]}
    </article>
  )
}

/** "How it works": the seven cards. Each fades in as it scrolls into view (and out again
 *  when it scrolls back below), and opens its sleeve on hover or keyboard focus. */
export function FeaturesSection() {
  const reduce = useReducedMotion()
  const list = useRef<HTMLDivElement>(null)
  const [visible, setVisible] = useState<Set<number>>(() => new Set())

  useEffect(() => {
    if (reduce || !list.current) return
    const io = new IntersectionObserver(
      (entries) =>
        setVisible((prev) => {
          const next = new Set(prev)
          for (const e of entries) {
            const i = Number((e.target as HTMLElement).dataset.index)
            if (e.isIntersecting) next.add(i)
            else if (e.boundingClientRect.top > 0) next.delete(i)
          }
          return next
        }),
      { threshold: 0.18, rootMargin: '0px 0px -40px 0px' },
    )
    list.current.querySelectorAll('.feature-row').forEach((row) => io.observe(row))
    return () => io.disconnect()
  }, [reduce])

  return (
    <section className="features-section" id="features" aria-labelledby="featuresTitle">
      <div className="musical-symphony-bg" aria-hidden="true">
        <div className="ambient-glow glow-1" />
        <div className="ambient-glow glow-2" />
        <div className="ambient-glow glow-3" />
        <span className="floating-musical-glyph glyph-1">𝄞</span>
        <span className="floating-musical-glyph glyph-2">♫</span>
        <span className="floating-musical-glyph glyph-3">𝄢</span>
        <span className="floating-musical-glyph glyph-4">𝄡</span>
        <span className="floating-musical-glyph glyph-5">♪</span>
        <svg className="bg-musical-svg" viewBox="0 0 1440 1200" preserveAspectRatio="none">
          <path className="staff-wave-path" d="M -100 210 C 320 80, 580 360, 960 200 C 1220 90, 1380 280, 1540 180" />
          <path className="melody-glow-ribbon" d="M -100 226 C 320 96, 580 376, 960 216 C 1220 106, 1380 296, 1540 196" />
          <path className="staff-wave-path" d="M -100 610 C 280 770, 640 430, 1020 610 C 1260 720, 1400 510, 1540 590" />
          <path className="melody-glow-ribbon" d="M -100 626 C 280 786, 640 446, 1020 626 C 1260 736, 1400 526, 1540 606" />
          <path className="staff-wave-path" d="M -100 990 C 360 850, 720 1100, 1080 940 C 1300 840, 1420 1020, 1540 940" />
          <circle className="acoustic-sound-ring" cx="720" cy="230" r="165" />
          <circle className="acoustic-sound-ring" cx="720" cy="615" r="195" />
          <circle className="acoustic-sound-ring" cx="720" cy="975" r="165" />
        </svg>
      </div>

      <div className="section-header">
        <h2 className="section-header-title" id="featuresTitle">
          How it works
        </h2>
        <span className="section-header-hint">Hover a card, or tab to it, to open its details</span>
      </div>

      <div className="features-container" role="list" aria-labelledby="featuresTitle" ref={list}>
        {FEATURES.map((f, i) => (
          <FeatureCard key={f.label} feature={f} index={i} revealed={reduce || visible.has(i)} />
        ))}
      </div>
    </section>
  )
}
