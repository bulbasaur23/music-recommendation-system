import { fireEvent, screen, within } from '@testing-library/react'
import App from '@/App'
import { renderWithProviders } from '@/test/render'

test('the home route renders the SEGUE title', () => {
  renderWithProviders(<App />, { route: '/' })
  expect(screen.getByRole('heading', { level: 1, name: 'SEGUE' })).toBeInTheDocument()
})

test('the search route exists', () => {
  renderWithProviders(<App />, { route: '/search' })
  expect(screen.getByRole('heading', { level: 1, name: 'Search' })).toBeInTheDocument()
})

test('an unknown address says so and links home', () => {
  renderWithProviders(<App />, { route: '/nope' })
  expect(screen.getByRole('heading', { level: 1, name: 'Page not found' })).toBeInTheDocument()
  expect(screen.getAllByRole('link', { name: /home/i }).length).toBeGreaterThan(0)
})

test('every page has the footer with the Apple credit', () => {
  renderWithProviders(<App />, { route: '/search' })
  expect(screen.getByRole('contentinfo')).toHaveTextContent('Artwork and song links from Apple')
})

test('arriving with a #hash scrolls to that section', () => {
  const into = vi.fn()
  Element.prototype.scrollIntoView = into
  renderWithProviders(<App />, { route: '/#hero' })
  expect(into).toHaveBeenCalledTimes(1)
  expect(into.mock.contexts[0]).toHaveProperty('id', 'hero')
})

test('clicking a section link again scrolls again (same address, new navigation)', async () => {
  const into = vi.fn()
  Element.prototype.scrollIntoView = into
  renderWithProviders(<App />, { route: '/' })
  const nav = screen.getByRole('navigation', { name: 'Main' })
  const link = within(nav).getByRole('link', { name: 'How it works' })
  fireEvent.click(link)
  fireEvent.click(link)
  const toFeatures = into.mock.contexts.filter((el) => (el as Element).id === 'features')
  expect(toFeatures).toHaveLength(2)
})

test('a malformed #hash does not break the page', () => {
  Element.prototype.scrollIntoView = vi.fn()
  renderWithProviders(<App />, { route: '/#%E0' })
  expect(screen.getByRole('heading', { level: 1, name: 'SEGUE' })).toBeInTheDocument()
})
