import { useEffect, useLayoutEffect, useRef, useState, type MouseEvent } from 'react'
import { Link, NavLink, useLocation, useNavigationType } from 'react-router'
import { PartsMark } from '@/components/PartsMark'
import { useExample } from '@/routes/home/useExample'
import { useReducedMotion } from './useMediaQuery'
import { ColourSwitcher } from './ColourSwitcher'

const SCROLLED_AT = 24 // px of scroll before the bar turns to paper

/** The home page's parts the navbar links to: the top, "How it works" (#how), "Analysis" (#why). */
type Section = 'home' | 'how' | 'why' | null
const sectionOfHash = (hash: string): Section => (hash === '#how' ? 'how' : hash === '#why' ? 'why' : 'home')

/** Which part of the home page is at the reading line (40% down the window): #why while it
 *  crosses the line, #how from its top until #why arrives (the six parts belong to it),
 *  the top before #how, nothing after #why. */
function sectionOnScreen(): Section {
  const how = document.getElementById('how')?.getBoundingClientRect()
  const why = document.getElementById('why')?.getBoundingClientRect()
  if (!how || !why) return 'home'
  const line = window.innerHeight * 0.4
  if (why.top <= line && why.bottom > line) return 'why'
  if (how.top <= line && why.top > line) return 'how'
  if (how.top > line) return 'home'
  return null
}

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
  const { pathname, hash } = useLocation()
  const navigation = useNavigationType()
  const reduce = useReducedMotion()
  const onHome = pathname === '/'
  const [scores, setScores] = useState<Record<string, number>>()
  const [scrolled, setScrolled] = useState(() => window.scrollY > SCROLLED_AT)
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

  // On the home page the mark follows the section: from the address first, then from scrolling
  const [section, setSection] = useState<Section>(() => sectionOfHash(hash))
  const [sectionFor, setSectionFor] = useState(pathname + hash)
  if (sectionFor !== pathname + hash) {
    setSectionFor(pathname + hash)
    setSection(sectionOfHash(hash))
  }

  // Paper after a little scroll, and the home page's section. A passive listener; React skips
  // the render when the answer hasn't changed, so most scroll events cost a comparison or two.
  useEffect(() => {
    const read = () => {
      setScrolled(window.scrollY > SCROLLED_AT)
      if (onHome) setSection(sectionOnScreen())
    }
    window.addEventListener('scroll', read, { passive: true })
    return () => window.removeEventListener('scroll', read)
  }, [onHome])

  // A new page opens at its top (the browser keeps the old scroll in a single-page app).
  // Back and Forward keep theirs; a #section link scrolls itself; ?changes on one page don't count.
  const lastPath = useRef(pathname)
  useLayoutEffect(() => {
    if (lastPath.current === pathname) return
    lastPath.current = pathname
    if (navigation !== 'POP' && !hash) window.scrollTo({ top: 0, left: 0, behavior: 'instant' })
  }, [pathname, hash, navigation])
  // Home (or the wordmark) while already on the home page: back to the top
  const toTop = (e: MouseEvent) => {
    if (!onHome) return
    if (!hash) e.preventDefault() // same address: nothing to navigate
    window.scrollTo({ top: 0, left: 0, behavior: reduce ? 'auto' : 'smooth' })
  }

  // One underline under the current page's link, measured after layout and on resize
  useLayoutEffect(() => {
    const el = list.current
    if (!el) return
    const measure = () => {
      const current = el.querySelector<HTMLElement>('a[aria-current]')
      // y: the bottom of the link's row (links wrap onto two rows on a phone)
      setUnderline(current ? { x: current.offsetLeft, y: current.offsetTop + current.offsetHeight, w: current.offsetWidth } : null)
    }
    measure()
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [pathname, section])

  return (
    <div className="hero-navbar-wrapper" ref={wrap} data-scrolled={scrolled ? 'true' : undefined}>
      {pathname === '/' && <ExampleScores onScores={setScores} />}
      <nav className="hero-navbar" aria-label="Main">
        <Link to="/" className="nav-brand" aria-label="Segue, home" data-cursor="HOME" onClick={toTop}>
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
            <Link to="/" data-cursor="HOME" onClick={toTop} aria-current={onHome && section === 'home' ? 'page' : undefined}>
              Home
            </Link>
          </li>
          <li>
            <NavLink to="/search" data-cursor="SEARCH">
              Search / Upload
            </NavLink>
          </li>
          <li>
            <Link to="/#how" data-cursor="HOW" aria-current={onHome && section === 'how' ? 'location' : undefined}>
              How it works
            </Link>
          </li>
          <li>
            <Link to="/#why" data-cursor="ANALYSE" aria-current={onHome && section === 'why' ? 'location' : undefined}>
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
