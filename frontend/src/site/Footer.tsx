import { useReducedMotion } from './useMediaQuery'

export function Footer() {
  const reduce = useReducedMotion()
  return (
    <footer className="colophon-section" id="colophon">
      <div className="colophon-grid">
        <div className="colophon-meta">
          <span className="colophon-title">Segue // find songs that sound alike</span>
          <span className="colophon-sub">
            Artwork and song links from Apple &bull; audio is analysed, then deleted &bull; colours from Sanzo Wada&rsquo;s{' '}
            <em>A Dictionary of Color Combinations</em>
          </span>
        </div>
        <a
          href="#top"
          className="back-to-top"
          data-cursor="TOP"
          onClick={(e) => {
            e.preventDefault()
            window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' })
          }}
        >
          &uarr; Back to top
        </a>
      </div>
    </footer>
  )
}
