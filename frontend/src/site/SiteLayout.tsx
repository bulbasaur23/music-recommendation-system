import { Outlet } from 'react-router'
import { Cursor } from './Cursor'
import { Footer } from './Footer'
import { SiteNav } from './SiteNav'
import { WakingBanner } from './WakingBanner'

/** Every page: paper grain, the column hairlines, cursor, navbar, the page, footer. */
export function SiteLayout() {
  return (
    <>
      <div className="paper-grain" aria-hidden="true" />
      <div className="arch-grid" aria-hidden="true">
        <span />
        <span />
        <span />
        <span />
      </div>
      <Cursor />
      <div id="top" />
      <SiteNav />
      <WakingBanner />
      <Outlet />
      <Footer />
    </>
  )
}
