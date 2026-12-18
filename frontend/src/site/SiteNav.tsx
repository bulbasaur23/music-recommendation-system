import { useEffect, useRef } from 'react'
import { Link, NavLink } from 'react-router'
import { ColourSwitcher } from './ColourSwitcher'

/** The prototype's navbar: brand, the four pages, the palette switcher. */
export function SiteNav() {
  const wrap = useRef<HTMLDivElement>(null)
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
  return (
    <div className="hero-navbar-wrapper" ref={wrap}>
      <nav className="hero-navbar" aria-label="Main">
        <Link to="/" className="nav-brand" data-cursor="HOME">
          <span className="status-pip" aria-hidden="true" />
          <span>Segue</span>
        </Link>
        <ul className="nav-page-links">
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
            <Link to="/#features" data-cursor="HOW">
              How it works
            </Link>
          </li>
          <li>
            <Link to="/#analysis" data-cursor="ANALYSE">
              Analysis
            </Link>
          </li>
          <li>
            <NavLink to="/settings" data-cursor="SETTINGS">
              Settings
            </NavLink>
          </li>
        </ul>
        <div className="nav-right-controls">
          <ColourSwitcher />
        </div>
      </nav>
    </div>
  )
}
