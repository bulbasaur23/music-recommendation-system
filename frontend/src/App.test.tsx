import { fireEvent, screen, within } from '@testing-library/react'
import App from '@/App'
import { renderWithProviders } from '@/test/render'

test('the home route renders its headline', () => {
  renderWithProviders(<App />, { route: '/' })
  expect(screen.getByRole('heading', { level: 1, name: 'Find songs that sound alike.' })).toBeInTheDocument()
})

test('the search route exists', () => {
  renderWithProviders(<App />, { route: '/search' })
  expect(screen.getByRole('heading', { level: 1, name: 'Which song should we start from?' })).toBeInTheDocument()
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
  renderWithProviders(<App />, { route: '/#opening' })
  expect(into).toHaveBeenCalledTimes(1)
  expect(into.mock.contexts[0]).toHaveProperty('id', 'opening')
})

test('clicking a section link again scrolls again (same address, new navigation)', async () => {
  const into = vi.fn()
  Element.prototype.scrollIntoView = into
  renderWithProviders(<App />, { route: '/' })
  const nav = screen.getByRole('navigation', { name: 'Main' })
  const link = within(nav).getByRole('link', { name: 'How it works' })
  fireEvent.click(link)
  fireEvent.click(link)
  const toFeatures = into.mock.contexts.filter((el) => (el as Element).id === 'how')
  expect(toFeatures).toHaveLength(2)
})

test('a malformed #hash does not break the page', () => {
  Element.prototype.scrollIntoView = vi.fn()
  renderWithProviders(<App />, { route: '/#%E0' })
  expect(screen.getByRole('heading', { level: 1, name: 'Find songs that sound alike.' })).toBeInTheDocument()
})

test('if the browser drops the smooth scroll, the page jumps to the section', () => {
  vi.useFakeTimers()
  const into = vi.fn() // the smooth scroll "happens" but the page doesn't move
  Element.prototype.scrollIntoView = into
  const rect = vi.spyOn(Element.prototype, 'getBoundingClientRect').mockReturnValue({ top: 768 } as DOMRect)
  try {
    renderWithProviders(<App />, { route: '/#how' })
    expect(into).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(500)
    expect(into).toHaveBeenCalledTimes(2)
    expect(into.mock.calls[1][0]).toMatchObject({ behavior: 'auto' })
  } finally {
    rect.mockRestore()
    vi.useRealTimers()
  }
})

test('when the smooth scroll works, nothing else moves the page', () => {
  vi.useFakeTimers()
  const into = vi.fn()
  Element.prototype.scrollIntoView = into
  try {
    renderWithProviders(<App />, { route: '/#how' }) // jsdom: the section reads as already at the top
    vi.advanceTimersByTime(500)
    expect(into).toHaveBeenCalledTimes(1)
  } finally {
    vi.useRealTimers()
  }
})

test('the footer is one plain line, no "//" label (stage 6)', () => {
  renderWithProviders(<App />, { route: '/search' })
  expect(screen.getByRole('contentinfo').textContent).not.toMatch(/\/\//)
})
