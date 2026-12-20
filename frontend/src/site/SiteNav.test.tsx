import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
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


// Stage 7: wordmark, six-bar mark, scroll state, sliding underline
const nav = () => screen.getByRole('navigation', { name: 'Main' })
const markBars = () => Array.from(document.querySelectorAll<HTMLElement>('.nav-brand .parts-mark-bar'))

test('the brand is a wordmark with a six-bar mark', () => {
  renderWithProviders(<App />, { route: '/settings' })
  const brand = within(nav()).getByRole('link', { name: 'Segue, home' })
  expect(brand.querySelector('.nav-wordmark')).toHaveTextContent('Segue')
  expect(markBars()).toHaveLength(6)
})

test("on the home page the mark's bars rise to the example's closest match's part scores", async () => {
  server.use(
    http.get('/api/map', () => HttpResponse.json(FOUR_SONGS)),
    http.get('/api/recommendations', () => HttpResponse.json(TEN_MATCHES)),
  )
  renderWithProviders(<App />, { route: '/' })
  await waitFor(() => expect(document.querySelector('.nav-brand .parts-mark')).toHaveAttribute('data-ready', 'true'))
  expect(markBars().map((b) => b.style.getPropertyValue('--h'))).toEqual(['0.18', '0.584', '0.419', '0.854', '0.295', '0.396'])
})

test('elsewhere the mark asks for nothing and keeps fixed heights', async () => {
  const asked: string[] = []
  server.use(http.get('/api/*', ({ request }) => (asked.push(new URL(request.url).pathname), HttpResponse.json({}, { status: 404 }))))
  renderWithProviders(<App />, { route: '/settings' })
  await new Promise((r) => setTimeout(r, 30))
  expect(asked.filter((p) => p === '/api/recommendations')).toEqual([])
  expect(document.querySelector('.nav-brand .parts-mark')).not.toHaveAttribute('data-ready')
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
