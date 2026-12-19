import { act, fireEvent, screen, within } from '@testing-library/react'
import { useState } from 'react'
import { http, HttpResponse } from 'msw/http'
import { BLUE_SKY_MATCHES, FOUR_SONGS, mapOut, recommendationsOut } from '@/test/fixtures'
import { renderWithProviders } from '@/test/render'
import { server } from '@/test/server'
import { AnalysisSection } from './AnalysisSection'
import { pickExample } from './exampleSong'

const urls: URL[] = []
function api(map: unknown, recs: unknown = BLUE_SKY_MATCHES, mapStatus = 200) {
  urls.length = 0
  server.use(
    http.get('/api/map', () => HttpResponse.json(map as object, { status: mapStatus })),
    http.get('/api/recommendations', ({ request }) => {
      urls.push(new URL(request.url))
      return HttpResponse.json(recs as object)
    }),
  )
}

test('pickExample: the first tour song, else the first song, else nothing', () => {
  const songs = (tour: boolean[]) => mapOut(tour.map((t, i) => ({ id: i + 10, x: 0, y: 0, nearest: null, title: 't', artist: 'a', genre: null, tour: t }))).songs
  expect(pickExample(songs([false, true, true]))).toBe(11)
  expect(pickExample(songs([false, false]))).toBe(10)
  expect(pickExample(songs([]))).toBeUndefined()
})

test('one song: the example, a map and its three closest matches', async () => {
  api(FOUR_SONGS)
  renderWithProviders(<AnalysisSection />)
  const card = (await screen.findByRole('heading', { level: 3, name: 'One song' })).closest('article')!
  expect(await within(card).findByText('Mr. Blue Sky')).toBeInTheDocument()
  expect(within(card).getByRole('img', { name: /Mr\. Blue Sky and its three closest matches/ })).toBeInTheDocument()
  expect(within(card).getByText("Songs close together sound alike. The directions mean nothing, and distance across the map isn't a score.")).toBeInTheDocument()
  const items = within(card).getAllByRole('listitem').map((li) => li.textContent)
  expect(items).toEqual([
    'Closest match: Golden Slumbers, The Beatles (45%)',
    '2nd closest: Be Her, Ibeyi (44%)',
    '3rd closest: Easy Lover, Philip Bailey (41%)',
  ])
})

test('two songs: overall score and the six part bars', async () => {
  api(FOUR_SONGS)
  renderWithProviders(<AnalysisSection />)
  const card = (await screen.findByRole('heading', { level: 3, name: 'Compare two songs' })).closest('article')!
  expect(await within(card).findByText('Golden Slumbers')).toBeInTheDocument()
  expect(within(card).getByText('45%')).toBeInTheDocument()
  const bars = within(card).getByRole('list', { name: 'Similarity in each part' })
  expect(within(bars).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
    'Timbre14%', 'Rhythm58%', 'Harmony42%', 'Dynamics85%', 'Genre30%', 'Overall sound40%',
  ])
})

test("the example doesn't count as use", async () => {
  api(FOUR_SONGS)
  renderWithProviders(<AnalysisSection />)
  await screen.findByText('Golden Slumbers')
  expect(urls[0].searchParams.get('touch')).toBe('false')
  expect(urls[0].searchParams.get('track_id')).toBe('1')
})

test('API down: a plain message, nothing else breaks', async () => {
  api({ error: 'internal', message: 'Something went wrong.' }, BLUE_SKY_MATCHES, 500)
  renderWithProviders(<AnalysisSection />)
  expect(await screen.findByText("The example isn't available right now.")).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 2, name: 'Analysis' })).toBeInTheDocument()
})

test('an empty catalog, or a song with no matches: nothing to show yet', async () => {
  api(mapOut([]))
  const first = renderWithProviders(<AnalysisSection />)
  expect(await screen.findByText('No example to show yet.')).toBeInTheDocument()
  first.unmount()
  api(FOUR_SONGS, recommendationsOut([]))
  renderWithProviders(<AnalysisSection />)
  expect(await screen.findByText('No example to show yet.')).toBeInTheDocument()
})

test('while loading, says so', async () => {
  api(FOUR_SONGS)
  renderWithProviders(<AnalysisSection />)
  expect(screen.getByRole('status')).toHaveTextContent('Loading the example…')
  await screen.findByText('Golden Slumbers') // let the request finish inside this test
})

test('a server that is still starting: the example appears once it is ready', async () => {
  let calls = 0
  server.use(
    http.get('/api/map', () => (++calls === 1 ? HttpResponse.json({ error: 'starting', message: 'The server is starting.' }, { status: 503 }) : HttpResponse.json(FOUR_SONGS))),
    http.get('/api/recommendations', () => HttpResponse.json(BLUE_SKY_MATCHES)),
  )
  renderWithProviders(<AnalysisSection />)
  expect(await screen.findByText('Golden Slumbers', {}, { timeout: 4000 })).toBeInTheDocument()
  expect(calls).toBeGreaterThanOrEqual(2) // asked again after "starting"
  const settled = calls
  await act(() => new Promise((r) => setTimeout(r, 300)))
  expect(calls).toBe(settled) // and stopped asking once it had the map
}, 8000)

test('the mini map is drawn once, not on every re-render', async () => {
  api(FOUR_SONGS)
  const clears = vi.spyOn(CanvasRenderingContext2D.prototype, 'clearRect')
  let bump: () => void = () => {}
  function Parent() {
    const [n, setN] = useState(0)
    bump = () => setN(n + 1)
    return (
      <>
        <AnalysisSection />
        <output>{n}</output>
      </>
    )
  }
  renderWithProviders(<Parent />)
  await screen.findByText('Golden Slumbers')
  await act(() => new Promise((r) => setTimeout(r, 50)))
  const drawn = clears.mock.calls.length
  act(() => bump()) // the parent re-renders; the map's data hasn't changed
  await act(() => new Promise((r) => setTimeout(r, 50)))
  expect(clears.mock.calls.length).toBe(drawn)
  clears.mockRestore()
})

test('"Compare these two" opens the same sheet with the example pair', async () => {
  api(FOUR_SONGS)
  renderWithProviders(<AnalysisSection />)
  fireEvent.click(await screen.findByRole('button', { name: 'Compare these two' }))
  const dialog = screen.getByRole('dialog')
  expect(within(dialog).getByRole('tab', { name: 'Why they match' })).toHaveAttribute('aria-selected', 'true')
  expect(within(dialog).getByRole('heading', { level: 2 })).toHaveTextContent(/and Golden Slumbers$/)
  fireEvent.keyDown(dialog, { key: 'Escape' })
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('the hero sheet links song A to Apple Music when Apple gives a link', async () => {
  const query = { ...BLUE_SKY_MATCHES.results[0].song, track_id: 1, title: 'Mr. Blue Sky', track_view_url: 'https://music.apple.com/song/a' }
  api(FOUR_SONGS, { ...BLUE_SKY_MATCHES, query })
  renderWithProviders(<AnalysisSection />)
  fireEvent.click(await screen.findByRole('button', { name: 'Compare these two' }))
  expect(within(screen.getByRole('dialog')).getByRole('link', { name: 'Open Mr. Blue Sky in Apple Music' })).toHaveAttribute('href', 'https://music.apple.com/song/a')
})
