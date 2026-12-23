import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { vi } from 'vitest'
import { http, HttpResponse } from 'msw/http'
import { FOUR_SONGS, TEN_MATCHES } from '@/test/fixtures'
import { server } from '@/test/server'
import App from '@/App'
import { renderWithProviders } from '@/test/render'

test('the navbar links to every page', () => {
  renderWithProviders(<App />, { route: '/' })
  const nav = screen.getByRole('navigation', { name: 'Main' })
  const link = (name: string) => within(nav).getByRole('link', { name })
  expect(link('Segue, home')).toHaveAttribute('href', '/')
  expect(link('Home')).toHaveAttribute('href', '/')
  expect(link('Search / Upload')).toHaveAttribute('href', '/search')
  expect(link('How it works')).toHaveAttribute('href', '/#how')
  expect(link('Analysis')).toHaveAttribute('href', '/#why')
  expect(link('Settings')).toHaveAttribute('href', '/settings')
  expect(within(nav).getByRole('group', { name: 'Main colour' })).toBeInTheDocument()
})

test('the current page is marked', () => {
  renderWithProviders(<App />, { route: '/search' })
  const nav = screen.getByRole('navigation', { name: 'Main' })
  expect(within(nav).getByRole('link', { name: 'Search / Upload' })).toHaveAttribute('aria-current', 'page')
  expect(within(nav).getByRole('link', { name: 'Home' })).not.toHaveAttribute('aria-current')
})


// The logo, scroll state, sliding underline
const nav = () => screen.getByRole('navigation', { name: 'Main' })

test('the brand is the SEGUE logo, once, and asks the API for nothing', async () => {
  const asked: string[] = []
  server.use(http.get('/api/*', ({ request }) => (asked.push(new URL(request.url).pathname), HttpResponse.json({}, { status: 404 }))))
  renderWithProviders(<App />, { route: '/settings' })
  const brand = within(nav()).getByRole('link', { name: 'Segue, home' })
  const logo = brand.querySelector('svg.nav-logo')!
  expect(logo).toHaveAttribute('aria-hidden', 'true') // the link already says "Segue, home"
  expect(logo.querySelector('path')).toHaveAttribute('fill', 'currentColor') // every palette's text colour
  expect(brand).toHaveTextContent('')
  await new Promise((r) => setTimeout(r, 30))
  expect(asked.filter((p) => p === '/api/recommendations')).toEqual([])
})

test('after 24 px of scroll the bar is marked scrolled, and unmarked at the top again', () => {
  renderWithProviders(<App />, { route: '/settings' })
  const wrap = document.querySelector('.hero-navbar-wrapper')!
  expect(wrap).not.toHaveAttribute('data-scrolled')
  act(() => {
    Object.defineProperty(window, 'scrollY', { value: 40, configurable: true })
    fireEvent.scroll(window)
  })
  expect(wrap).toHaveAttribute('data-scrolled', 'true')
  act(() => {
    Object.defineProperty(window, 'scrollY', { value: 0, configurable: true })
    fireEvent.scroll(window)
  })
  expect(wrap).not.toHaveAttribute('data-scrolled')
})

test('one underline sits under the current page link; no current link, no underline', () => {
  const { unmount } = renderWithProviders(<App />, { route: '/settings' })
  const list = nav().querySelector('.nav-page-links') as HTMLElement
  expect(list.querySelector('.nav-underline')).toBeInTheDocument()
  expect(list).toHaveAttribute('data-underline', 'on')
  expect(list.style.getPropertyValue('--ux')).not.toBe('')
  expect(list.style.getPropertyValue('--uw')).not.toBe('')
  expect(list.style.getPropertyValue('--uy')).not.toBe('') // links wrap onto rows on a phone: the underline follows the row
  unmount()
  renderWithProviders(<App />, { route: '/no-such-page' })
  expect(screen.getByRole('navigation', { name: 'Main' }).querySelector('.nav-page-links')).toHaveAttribute('data-underline', 'off')
})


// User report (stage 7): the underline stayed under Home on the home page's sections, and
// Home didn't take you to the top
const link = (name: string) => within(nav()).getByRole('link', { name })

test('/#how marks "How it works" and /#why marks "Analysis", not Home', () => {
  Element.prototype.scrollIntoView = vi.fn() // jsdom has none; the home page scrolls to #how itself
  const { unmount } = renderWithProviders(<App />, { route: '/#how' })
  expect(link('How it works')).toHaveAttribute('aria-current', 'location')
  expect(link('Home')).not.toHaveAttribute('aria-current')
  unmount()
  renderWithProviders(<App />, { route: '/#why' })
  expect(link('Analysis')).toHaveAttribute('aria-current', 'location')
  expect(link('Home')).not.toHaveAttribute('aria-current')
})

test('scrolling the home page moves the mark to the section on screen, and back to Home at the top', async () => {
  server.use(
    http.get('/api/map', () => HttpResponse.json(FOUR_SONGS)),
    http.get('/api/recommendations', () => HttpResponse.json(TEN_MATCHES)),
  )
  renderWithProviders(<App />, { route: '/' })
  const how = document.getElementById('how')!
  const why = document.getElementById('why')!
  const place = (el: Element, top: number, height: number) =>
    vi.spyOn(el, 'getBoundingClientRect').mockReturnValue({ top, bottom: top + height, left: 0, right: 0, width: 0, height, x: 0, y: top, toJSON: () => ({}) } as DOMRect)
  const scroll = () => act(() => void fireEvent.scroll(window))
  place(how, 100, 900)
  place(why, 2000, 900)
  scroll()
  expect(link('How it works')).toHaveAttribute('aria-current', 'location')
  place(how, -2000, 900)
  place(why, 50, 900)
  scroll()
  expect(link('Analysis')).toHaveAttribute('aria-current', 'location')
  place(how, 900, 900)
  place(why, 3000, 900)
  scroll()
  expect(link('Home')).toHaveAttribute('aria-current', 'page')
  expect(link('How it works')).not.toHaveAttribute('aria-current')
})

test('Home, clicked on the home page, goes back to the top', () => {
  const to = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  renderWithProviders(<App />, { route: '/' })
  to.mockClear()
  fireEvent.click(link('Home'))
  expect(to).toHaveBeenCalledWith(expect.objectContaining({ top: 0 }))
})

test('changing page opens the new page at the top', async () => {
  const to = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  renderWithProviders(<App />, { route: '/settings' })
  to.mockClear()
  fireEvent.click(link('Home'))
  await waitFor(() => expect(to).toHaveBeenCalledWith(expect.objectContaining({ top: 0 })))
})

test('a change inside the search page (its address) does not jump to the top', async () => {
  const to = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  renderWithProviders(<App />, { route: '/search' })
  to.mockClear()
  fireEvent.click(screen.getByRole('radio', { name: 'Same groove' })) // writes ?parts=
  await new Promise((r) => setTimeout(r, 30))
  expect(to).not.toHaveBeenCalledWith(expect.objectContaining({ top: 0 }))
})

test('the underline is measured again when the links change width (the web font arriving late)', () => {
  const watched = new Map<Element, () => void>()
  vi.stubGlobal(
    'ResizeObserver',
    class {
      run: () => void
      constructor(run: () => void) {
        this.run = run
      }
      observe(el: Element) {
        watched.set(el, this.run)
      }
      unobserve() {}
      disconnect() {}
    },
  )
  let left = 100
  const spy = vi.spyOn(HTMLElement.prototype, 'offsetLeft', 'get').mockImplementation(() => left)
  try {
    renderWithProviders(<App />, { route: '/search' })
    const list = document.querySelector<HTMLElement>('.nav-page-links')!
    expect(list.style.getPropertyValue('--ux')).toBe('100px')
    left = 112
    // The list items, not the links: a browser reports no size changes for inline elements
    const item = within(nav()).getByRole('link', { name: 'Home' }).closest('li')! // an earlier word pushes the rest along
    act(() => watched.get(item)?.())
    expect(list.style.getPropertyValue('--ux')).toBe('112px')
  } finally {
    spy.mockRestore()
    vi.unstubAllGlobals()
  }
})
