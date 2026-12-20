import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router'
import { PartsMark } from '@/components/PartsMark'
import { useExample } from '@/routes/home/useExample'
import { ColourSwitcher } from './ColourSwitcher'

const SCROLLED_AT = 24 // px of scroll before the bar turns to paper

/** On the home page only: hands the example's closest match's part scores to the mark.
 *  HomePage asks for the same example, so this shares its cache and sends nothing new. */
function ExampleScores({ onScores }: { onScores(scores: Record<string, number>): void }) {
  const ex = useExample()
  const best = ex.state === 'ready' ? ex.recs.results[0]?.breakdown : undefined
  useEffect(() => {
    if (best) onScores(best)
  }, [best, onScores])
  return null
}

/** The navbar: wordmark with the six-bar mark, the pages, the palette switcher. */
export function SiteNav() {
  const wrap = useRef<HTMLDivElement>(null)
  const list = useRef<HTMLUListElement>(null)
  const { pathname } = useLocation()
  const [scores, setScores] = useState<Record<string, number>>()
  const [scrolled, setScrolled] = useState(false)
  const [underline, setUnderline] = useState<{ x: number; y: number; w: number } | null>(null)

  // Pages size their first screen to the window minus the navbar: publish its height
  useEffect(() => {
    const el = wrap.current
    if (!el) return
    const set = () => document.documentElement.style.setProperty('--nav-h', `${el.offsetHeight}px`)
    set()
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(set)
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  // Paper after a little scroll. A passive listener; React skips the render when the
  // answer hasn't changed, so most scroll events cost one comparison.
  useEffect(() => {
    const read = () => setScrolled(window.scrollY > SCROLLED_AT)
    read()
    window.addEventListener('scroll', read, { passive: true })
    return () => window.removeEventListener('scroll', read)
  }, [])

  // One underline under the current page's link, measured after layout and on resize
  useLayoutEffect(() => {
    const el = list.current
    if (!el) return
    const measure = () => {
      const current = el.querySelector<HTMLElement>('a[aria-current="page"]')
      // y: the bottom of the link's row (links wrap onto two rows on a phone)
      setUnderline(current ? { x: current.offsetLeft, y: current.offsetTop + current.offsetHeight, w: current.offsetWidth } : null)
    }
    measure()
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [pathname])

  return (
    <div className="hero-navbar-wrapper" ref={wrap} data-scrolled={scrolled ? 'true' : undefined}>
      {pathname === '/' && <ExampleScores onScores={setScores} />}
      <nav className="hero-navbar" aria-label="Main">
        <Link to="/" className="nav-brand" aria-label="Segue, home" data-cursor="HOME">
          <PartsMark scores={scores} />
          <span className="nav-wordmark">Segue</span>
        </Link>
        <ul
          className="nav-page-links"
          ref={list}
          data-underline={underline ? 'on' : 'off'}
          style={underline ? { ['--ux' as string]: `${underline.x}px`, ['--uy' as string]: `${underline.y}px`, ['--uw' as string]: String(underline.w) } : undefined}
        >
          <li>
            <NavLink to="/" end data-cursor="HOME">
              Home
            </NavLink>
          </li>
          <li>
            <NavLink to="/search" data-cursor="SEARCH">
              Search / Upload
            </NavLink>
          </li>
          <li>
            <Link to="/#how" data-cursor="HOW">
              How it works
            </Link>
          </li>
          <li>
            <Link to="/#why" data-cursor="ANALYSE">
              Analysis
            </Link>
          </li>
          <li>
            <NavLink to="/settings" data-cursor="SETTINGS">
              Settings
            </NavLink>
          </li>
          <li className="nav-underline" aria-hidden="true" role="presentation" />
        </ul>
        <div className="nav-right-controls">
          <ColourSwitcher />
        </div>
      </nav>
    </div>
  )
}
