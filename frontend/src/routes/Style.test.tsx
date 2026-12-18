import { act, screen } from '@testing-library/react'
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
  renderWithProviders(<App />, { route: '/style' })
  expect(screen.getByRole('heading', { level: 1, name: 'Style' })).toBeInTheDocument()
  for (const name of ['Blue violet', 'Olive buff', 'Pinkish cinnamon']) {
    expect(screen.getAllByText(name).length).toBeGreaterThan(0)
  }
  expect(screen.getByRole('heading', { level: 2, name: 'Violet' })).toBeInTheDocument()
  await act(() => userEvent.click(screen.getByRole('button', { name: 'Olive' })))
  expect(document.documentElement.dataset.theme).toBe('olive')
  expect(screen.getByRole('heading', { level: 2, name: 'Olive' })).toBeInTheDocument()
})

test('draws the real map', async () => {
  answer(FOUR_SONGS)
  renderWithProviders(<App />, { route: '/style' })
  expect(await screen.findByRole('img', { name: 'Map of 4 songs' })).toBeInTheDocument()
})

test('renders an empty map message', async () => {
  answer(mapOut([], 3))
  renderWithProviders(<App />, { route: '/style' })
  expect(await screen.findByText(/map appears once the catalog has 10 songs/i)).toBeInTheDocument()
})

test('a big catalog with no layout yet says so, not "needs 10 songs" (review minor 1)', async () => {
  answer(mapOut([], 343))
  renderWithProviders(<App />, { route: '/style' })
  expect(await screen.findByText(/hasn.t been laid out yet/i)).toBeInTheDocument()
  expect(screen.queryByText(/10 songs/)).not.toBeInTheDocument()
})

test('says why the map is missing when the API fails', async () => {
  answer({ error: 'unavailable', message: "The server couldn't load its data and is retrying." }, 503)
  renderWithProviders(<App />, { route: '/style' })
  expect(await screen.findByText("The server couldn't load its data and is retrying.")).toBeInTheDocument()
})

test('lists the six genre families', () => {
  answer(FOUR_SONGS)
  renderWithProviders(<App />, { route: '/style' })
  for (const label of ['Pop & dance', 'Rock & metal', 'Hip-hop & R&B', 'Country & folk', 'Jazz, blues & classical', 'Reggae & dancehall']) {
    expect(screen.getByText(label)).toBeInTheDocument()
  }
})
