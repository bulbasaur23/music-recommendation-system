import { screen } from '@testing-library/react'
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
  expect(screen.getByRole('contentinfo')).toHaveTextContent('Previews and artwork from Apple')
})

test('arriving with a #hash scrolls to that section', () => {
  const into = vi.fn()
  Element.prototype.scrollIntoView = into
  renderWithProviders(<App />, { route: '/#hero' })
  expect(into).toHaveBeenCalledTimes(1)
  expect(into.mock.contexts[0]).toHaveProperty('id', 'hero')
})
