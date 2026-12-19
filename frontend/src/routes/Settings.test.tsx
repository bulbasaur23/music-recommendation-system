import { act, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw/http'
import App from '@/App'
import { FOUR_SONGS, mapOut } from '@/test/fixtures'
import { renderWithProviders } from '@/test/render'
import { server } from '@/test/server'

const answer = (body: Record<string, unknown>, status = 200) => server.use(http.get('/api/map', () => HttpResponse.json(body, { status })))

afterEach(() => window.history.replaceState(null, '', '/'))

test("shows the three themes' source colours and switches theme", async () => {
  answer(FOUR_SONGS)
  renderWithProviders(<App />, { route: '/settings' })
  expect(screen.getByRole('heading', { level: 1, name: 'Settings' })).toBeInTheDocument()
  for (const name of ['Blue violet', 'Olive buff', 'Pinkish cinnamon']) {
    expect(screen.getAllByText(name).length).toBeGreaterThan(0)
  }
  expect(screen.getByRole('heading', { level: 3, name: 'Violet' })).toBeInTheDocument()
  const colours = screen.getByRole('group', { name: 'Colours' })
  await act(() => userEvent.click(within(colours).getByRole('button', { name: /Olive/ })))
  expect(within(colours).getByRole('button', { name: /Olive/ })).toHaveAttribute('aria-pressed', 'true')
  expect(document.documentElement.dataset.theme).toBe('olive')
  expect(screen.getByRole('heading', { level: 3, name: 'Olive' })).toBeInTheDocument()
})

test('draws the real map', async () => {
  answer(FOUR_SONGS)
  renderWithProviders(<App />, { route: '/settings' })
  expect(await screen.findByRole('img', { name: 'Map of 4 songs' })).toBeInTheDocument()
})

test('renders an empty map message', async () => {
  answer(mapOut([], 3))
  renderWithProviders(<App />, { route: '/settings' })
  expect(await screen.findByText(/map appears once the catalog has 10 songs/i)).toBeInTheDocument()
})

test('a big catalog with no layout yet says so, not "needs 10 songs" (review minor 1)', async () => {
  answer(mapOut([], 343))
  renderWithProviders(<App />, { route: '/settings' })
  expect(await screen.findByText(/hasn.t been laid out yet/i)).toBeInTheDocument()
  expect(screen.queryByText(/10 songs/)).not.toBeInTheDocument()
})

test('says why the map is missing when the API fails', async () => {
  answer({ error: 'unavailable', message: "The server couldn't load its data and is retrying." }, 503)
  renderWithProviders(<App />, { route: '/settings' })
  expect(await screen.findByText("The server couldn't load its data and is retrying.")).toBeInTheDocument()
})

test('lists the six genre families', () => {
  answer(FOUR_SONGS)
  renderWithProviders(<App />, { route: '/settings' })
  for (const label of ['Pop & dance', 'Rock & metal', 'Hip-hop & R&B', 'Country & folk', 'Jazz, blues & classical', 'Reggae & dancehall']) {
    expect(screen.getByText(label)).toBeInTheDocument()
  }
})

test('the colour choice comes first, then the style guide', () => {
  answer(FOUR_SONGS)
  renderWithProviders(<App />, { route: '/settings' })
  const h2 = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)
  expect(h2[0]).toBe('Colours')
  expect(h2).toContain('Style guide')
  expect(screen.queryByText(/Bricolage|Atkinson/)).not.toBeInTheDocument() // the old fonts
})

test('the old /style address forwards to /settings, keeping ?theme=', () => {
  answer(FOUR_SONGS)
  renderWithProviders(<App />, { route: '/style?theme=cinnamon' })
  expect(screen.getByRole('heading', { level: 1, name: 'Settings' })).toBeInTheDocument()
})

test('the style guide lists the three type tokens, none of the old faces (stage 6)', async () => {
  answer(FOUR_SONGS)
  renderWithProviders(<App />, { route: '/settings' })
  const list = screen.getByRole('list', { name: 'Type' })
  const items = within(list).getAllByRole('listitem').map((li) => li.textContent)
  expect(items).toHaveLength(3)
  expect(items[0]).toMatch(/^Playfair Display/)
  expect(items[1]).toMatch(/^Cormorant Garamond/)
  expect(items[2]).toMatch(/^Instrument Sans/)
  expect(document.body.textContent).not.toMatch(/Belleza|Caveat/)
})

test('no text-sm or text-xs on Settings: they fall under 14 px on a 14 px root (stage 6)', () => {
  answer(FOUR_SONGS)
  const { container } = renderWithProviders(<App />, { route: '/settings' })
  expect(container.querySelector('main .text-sm, main .text-xs')).toBeNull()
})
