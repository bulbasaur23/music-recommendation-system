import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw/http'
import { useLocation, useNavigate } from 'react-router'
import App from '@/App'
import { profileOut, recommendationsOut, songOut } from '@/test/fixtures'
import { renderWithProviders } from '@/test/render'
import { server } from '@/test/server'

const BLUE = songOut(1, 'Mr. Blue Sky', 'Electric Light Orchestra')
const GOLDEN = { song: songOut(2, 'Golden Slumbers', 'The Beatles'), score: 0.449, parts: [0.143, 0.584, 0.419, 0.854, 0.295, 0.396] }
const TEN = {
  ...recommendationsOut([GOLDEN, ...Array.from({ length: 9 }, (_, i) => ({ song: songOut(i + 3, `Song ${i + 3}`, `Artist ${i + 3}`), score: 0.4 - i * 0.01, parts: [0.3, 0.3, 0.3, 0.3, 0.3, 0.3] }))]),
  query: BLUE,
}
const recUrls: URL[] = []

function api(recs: (url: URL) => Response | Promise<Response> = () => HttpResponse.json(TEN)) {
  recUrls.length = 0
  server.use(
    http.get('/api/recommendations', ({ request }) => {
      const url = new URL(request.url)
      recUrls.push(url)
      return recs(url)
    }),
  )
}
async function rows() {
  const list = await screen.findByRole('list', { name: 'Matches, closest first' })
  return (await within(list).findAllByRole('listitem')).filter((li) => li.parentElement === list) // not the bars inside
}

test('a shared link (?song=) shows ten matches, closest first, and names the song', async () => {
  api()
  renderWithProviders(<App />, { route: '/search?song=1' })
  const items = await rows()
  expect(items).toHaveLength(10)
  expect(items[0]).toHaveTextContent('Closest match')
  expect(items[0]).toHaveTextContent('Golden Slumbers')
  expect(items[0]).toHaveTextContent('45%')
  expect(items[1]).toHaveTextContent('2nd closest')
  expect(screen.getByText('Matches for Mr. Blue Sky by Electric Light Orchestra')).toBeInTheDocument()
})

test('a match shows why: six part bars and its best and worst part', async () => {
  api()
  renderWithProviders(<App />, { route: '/search?song=1' })
  const first = (await rows())[0]
  const bars = within(first).getByRole('list', { name: 'Similarity in each part' })
  expect(within(bars).getAllByRole('listitem').map((li) => li.textContent)).toEqual(['Timbre14%', 'Rhythm58%', 'Harmony42%', 'Dynamics85%', 'Genre30%', 'Overall sound40%'])
  expect(first).toHaveTextContent('Most alike in dynamics (85%), least in timbre (14%).')
})

test('switching a part off asks again with groups= and keeps the list on screen meanwhile', async () => {
  let hold: (() => void) | undefined
  api(async (url) => {
    if (url.searchParams.get('groups')) await new Promise<void>((r) => (hold = r))
    return HttpResponse.json(TEN)
  })
  renderWithProviders(<App />, { route: '/search?song=1' })
  await rows()
  fireEvent.click(screen.getByRole('button', { name: 'Timbre' }))
  await waitFor(() => expect(hold).toBeDefined())
  expect(recUrls.at(-1)!.searchParams.get('groups')).toBe('rhythm,harmony,dynamics,genre,clap')
  expect(await rows()).toHaveLength(10) // still shown while the new answer loads
  const first = (await rows())[0]
  expect(within(first).getByText('Timbre (off)')).toBeInTheDocument()
  act(() => hold!())
})

test('picking an iTunes song analyses it, then shows its matches', async () => {
  api()
  const posts: string[] = []
  server.use(
    http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [{ ...BLUE, track_id: null, itunes_track_id: 555 }] })),
    http.post('/api/analyze/itunes/:id', ({ params }) => {
      posts.push(String(params.id))
      return HttpResponse.json({ track_id: 1, analysis_id: null, song: BLUE, stored: true })
    }),
  )
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(screen.getByRole('combobox', { name: 'Song title or artist' }), { target: { value: 'blue sky' } })
  fireEvent.click(await screen.findByRole('option', { name: /Mr\. Blue Sky/ }))
  expect(await rows()).toHaveLength(10)
  expect(posts).toEqual(['555'])
  expect(recUrls[0].searchParams.get('track_id')).toBe('1')
})

test("an iTunes song that wasn't stored is recommended from its analysis, and the status says the link can't be shared", async () => {
  api()
  server.use(
    http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [{ ...BLUE, track_id: null, itunes_track_id: 556 }] })),
    http.post('/api/analyze/itunes/:id', () => HttpResponse.json({ track_id: null, analysis_id: 'abc', song: { ...BLUE, track_id: null }, stored: false })),
  )
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(screen.getByRole('combobox', { name: 'Song title or artist' }), { target: { value: 'blue sky' } })
  fireEvent.click(await screen.findByRole('option', { name: /Mr\. Blue Sky/ }))
  expect(await rows()).toHaveLength(10)
  expect(recUrls[0].searchParams.get('analysis_id')).toBe('abc')
  expect(screen.getByText(/can't be shared/)).toBeInTheDocument()
})

test('a link to a song that is gone says so, and search still works', async () => {
  api(() => HttpResponse.json({ error: 'not_found', message: "We couldn't find that song." }, { status: 404 }))
  renderWithProviders(<App />, { route: '/search?song=999999' })
  expect(await screen.findByText("We couldn't find that song.")).toBeInTheDocument()
  expect(screen.getByRole('combobox', { name: 'Song title or artist' })).toBeEnabled()
})

test('a busy server: its message and a Try again button that asks again', async () => {
  let calls = 0
  server.use(
    http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [{ ...BLUE, track_id: null, itunes_track_id: 557 }] })),
    http.post('/api/analyze/itunes/:id', () => {
      calls++
      return HttpResponse.json({ error: 'busy', message: 'The server is analysing other songs. Try again in a moment.' }, { status: 503 })
    }),
  )
  api()
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(screen.getByRole('combobox', { name: 'Song title or artist' }), { target: { value: 'blue sky' } })
  fireEvent.click(await screen.findByRole('option', { name: /Mr\. Blue Sky/ }))
  expect(await screen.findByText('The server is analysing other songs. Try again in a moment.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await waitFor(() => expect(calls).toBe(2))
})

function Back() {
  const navigate = useNavigate()
  return (
    <button type="button" onClick={() => navigate(-1)}>
      Go back
    </button>
  )
}

test('Back after an analysed (not stored) song shows the previous song again', async () => {
  api((url) => HttpResponse.json(url.searchParams.get('analysis_id') ? { ...TEN, query: null, results: TEN.results.slice(0, 3) } : TEN))
  server.use(
    http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [{ ...BLUE, title: 'Unstored', track_id: null, itunes_track_id: 558 }] })),
    http.post('/api/analyze/itunes/:id', () => HttpResponse.json({ track_id: null, analysis_id: 'abc', song: { ...BLUE, title: 'Unstored', track_id: null }, stored: false })),
  )
  renderWithProviders(
    <>
      <App />
      <Back />
    </>,
    { route: '/search?song=1' },
  )
  expect(await rows()).toHaveLength(10)
  fireEvent.change(screen.getByRole('combobox', { name: 'Song title or artist' }), { target: { value: 'unstored' } })
  fireEvent.click(await screen.findByRole('option', { name: /Unstored/ }))
  await waitFor(async () => expect(await rows()).toHaveLength(3))
  fireEvent.click(screen.getByRole('button', { name: 'Go back' }))
  await waitFor(async () => expect(await rows()).toHaveLength(10))
  expect(screen.getByText('Matches for Mr. Blue Sky by Electric Light Orchestra')).toBeInTheDocument()
})

test('keyboard: a row closes when focus moves to the next row, even from its own buttons', async () => {
  const linked = { ...TEN, results: TEN.results.map((r, i) => ({ ...r, song: { ...r.song, track_view_url: `https://music.apple.com/song/${i}` } })) }
  api(() => HttpResponse.json(linked))
  renderWithProviders(<App />, { route: '/search?song=1' })
  const [first, second] = await rows()
  const bar1 = within(first).getAllByRole('button')[0]
  const play1 = within(first).getByRole('link', { name: 'Open in Apple Music' })
  const bar2 = within(second).getAllByRole('button')[0]
  act(() => bar1.focus())
  expect(first).toHaveClass('pinned')
  act(() => play1.focus())
  expect(first).toHaveClass('pinned') // still inside the row
  act(() => bar2.focus())
  expect(first).not.toHaveClass('pinned')
})

function ShowKey() {
  return <output data-testid="location-key">{useLocation().key}</output>
}

test('an expired analysis offers to analyse the song again', async () => {
  let posts = 0
  api((url) =>
    url.searchParams.get('analysis_id')
      ? HttpResponse.json({ error: 'expired', message: 'That analysis has expired. Analyse the song again.' }, { status: 404 })
      : HttpResponse.json(TEN),
  )
  server.use(
    http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [{ ...BLUE, track_id: null, itunes_track_id: 559 }] })),
    http.post('/api/analyze/itunes/:id', () => (posts++, HttpResponse.json({ track_id: null, analysis_id: 'old', song: { ...BLUE, track_id: null }, stored: false }))),
  )
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(screen.getByRole('combobox', { name: 'Song title or artist' }), { target: { value: 'blue sky' } })
  fireEvent.click(await screen.findByRole('option', { name: /Mr\. Blue Sky/ }))
  expect(await screen.findByText('That analysis has expired. Analyse the song again.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Analyse again' }))
  await waitFor(() => expect(posts).toBe(2))
})

test('matches without the song\'s name still say whose matches they are', async () => {
  api(() => HttpResponse.json({ ...TEN, query: null }))
  renderWithProviders(<App />, { route: '/search?song=1' })
  await rows()
  expect(screen.getByText('Matches for the chosen song')).toBeInTheDocument()
})

test('picking the song already shown adds no history entry', async () => {
  api()
  server.use(http.get('/api/search', () => HttpResponse.json({ catalog: [BLUE], itunes: [] })))
  renderWithProviders(
    <>
      <App />
      <ShowKey />
    </>,
    { route: '/search?song=1' },
  )
  await rows()
  const key = screen.getByTestId('location-key').textContent
  fireEvent.change(screen.getByRole('combobox', { name: 'Song title or artist' }), { target: { value: 'blue sky' } })
  fireEvent.click(await screen.findByRole('option', { name: /Mr\. Blue Sky/ }))
  expect(screen.getByTestId('location-key').textContent).toBe(key)
})

test('matches link to the song on Apple Music and nothing plays on the site', async () => {
  const linked = { ...TEN, results: TEN.results.map((r, i) => ({ ...r, song: { ...r.song, preview_url: 'https://audio.example/x.m4a', track_view_url: i === 0 ? null : `https://music.apple.com/song/${i}` } })) }
  api(() => HttpResponse.json(linked))
  const made = vi.spyOn(document, 'createElement')
  renderWithProviders(<App />, { route: '/search?song=1' })
  const [first, second] = await rows()
  expect(screen.queryByRole('button', { name: /preview/i })).toBeNull()
  expect(made.mock.calls.some(([tag]) => String(tag).toLowerCase() === 'audio')).toBe(false)
  const link = within(second).getByRole('link', { name: 'Open in Apple Music' })
  expect(link).toHaveAttribute('href', 'https://music.apple.com/song/1')
  expect(link).toHaveAttribute('target', '_blank')
  expect(link.getAttribute('rel')).toContain('noreferrer')
  expect(within(first).queryByRole('link', { name: 'Open in Apple Music' })).toBeNull() // Apple gave no link
  expect(within(first).getByText('No Apple Music link')).toBeInTheDocument()
  made.mockRestore()
})

test('clicking a match opens the sheet for that pair; closing returns focus to the row', async () => {
  api()
  renderWithProviders(<App />, { route: '/search?song=1' })
  const [first] = await rows()
  const bar = within(first).getAllByRole('button')[0]
  expect(bar).toHaveAttribute('aria-haspopup', 'dialog')
  act(() => bar.focus())
  fireEvent.click(bar)
  const dialog = screen.getByRole('dialog', { name: 'Mr. Blue Sky and Golden Slumbers' })
  expect(within(dialog).getByText('Closest match')).toBeInTheDocument()
  expect(within(dialog).getByText('118 vs 124 BPM')).toBeInTheDocument() // query_profile vs the match's profile
  fireEvent.click(within(dialog).getByRole('button', { name: 'Close' }))
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(bar).toHaveFocus()
})

function GoElsewhere() {
  const navigate = useNavigate()
  return (
    <button type="button" onClick={() => navigate('/search?song=2')}>
      Elsewhere
    </button>
  )
}

test('a change of address (Back, a link) closes the sheet', async () => {
  api()
  renderWithProviders(
    <>
      <App />
      <GoElsewhere />
    </>,
    { route: '/search?song=1' },
  )
  const items = await rows()
  fireEvent.click(within(items[1]).getAllByRole('button')[0])
  expect(screen.getByRole('dialog')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Elsewhere', hidden: true }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})
test('an analysed song (not stored) opens the sheet with its in-memory profile', async () => {
  api((url) => HttpResponse.json(url.searchParams.get('analysis_id') ? { ...TEN, query: null, query_profile: profileOut({ key: 'D minor' }) } : TEN))
  server.use(
    http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [{ ...BLUE, title: 'Unstored', track_id: null, itunes_track_id: 558 }] })),
    http.post('/api/analyze/itunes/:id', () => HttpResponse.json({ track_id: null, analysis_id: 'abc', song: { ...BLUE, title: 'Unstored', track_id: null }, stored: false })),
  )
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(screen.getByRole('combobox', { name: 'Song title or artist' }), { target: { value: 'unstored' } })
  fireEvent.click(await screen.findByRole('option', { name: /Unstored/ }))
  const [first] = await rows()
  fireEvent.click(within(first).getAllByRole('button')[0])
  const dialog = screen.getByRole('dialog', { name: 'Unstored and Golden Slumbers' })
  fireEvent.click(within(dialog).getByRole('tab', { name: 'Facts' }))
  expect(within(dialog).getByText('D minor')).toBeInTheDocument()
})

function BackButton() {
  const navigate = useNavigate()
  return (
    <button type="button" onClick={() => navigate(-1)}>
      History back
    </button>
  )
}

test('after leaving, coming back to the same entry does not reopen the sheet', async () => {
  api()
  renderWithProviders(
    <>
      <App />
      <GoElsewhere />
      <BackButton />
    </>,
    { route: '/search?song=1' },
  )
  const items = await rows()
  fireEvent.click(within(items[1]).getAllByRole('button')[0])
  expect(screen.getByRole('dialog')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Elsewhere', hidden: true }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  fireEvent.click(screen.getByRole('button', { name: 'History back' }))
  await rows()
  expect(screen.queryByRole('dialog')).toBeNull()
})

function ToSongTwo() {
  const navigate = useNavigate()
  const { search } = useLocation()
  return (
    <>
      <button type="button" onClick={() => navigate('/search?song=2')}>
        To song 2
      </button>
      <output aria-label="address">{search}</output>
    </>
  )
}

const UNSTORED = { ...BLUE, title: 'Unstored', track_id: null, itunes_track_id: 560 }

test('Back while a song is being analysed: the finished analysis does not move the page', async () => {
  let finish: (r: Response) => void = () => {}
  api()
  server.use(
    http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [UNSTORED] })),
    http.post('/api/analyze/itunes/:id', () => new Promise<Response>((resolve) => (finish = resolve))),
  )
  renderWithProviders(
    <>
      <App />
      <ToSongTwo />
      <Back />
    </>,
    { route: '/search?song=1' },
  )
  await rows()
  fireEvent.click(screen.getByRole('button', { name: 'To song 2', hidden: true }))
  await waitFor(() => expect(screen.getByLabelText('address')).toHaveTextContent('?song=2'))
  fireEvent.change(screen.getByRole('combobox', { name: 'Song title or artist' }), { target: { value: 'unstored' } })
  fireEvent.click(await screen.findByRole('option', { name: /Unstored/ }))
  expect(await screen.findByText('Analysing the song…')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Go back', hidden: true }))
  await waitFor(() => expect(screen.getByLabelText('address')).toHaveTextContent('?song=1'))
  await act(async () => finish(HttpResponse.json({ track_id: 9, analysis_id: null, song: { ...UNSTORED, track_id: 9 }, stored: true })))
  await new Promise((r) => setTimeout(r, 50))
  expect(screen.getByLabelText('address')).toHaveTextContent('?song=1')
  expect(await rows()).toHaveLength(10)
})

test("Back after a failed analysis: the error goes and the song's matches show", async () => {
  api()
  server.use(
    http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [UNSTORED] })),
    http.post('/api/analyze/itunes/:id', () => HttpResponse.json({ error: 'busy', message: 'The server is analysing other songs. Try again in a moment.' }, { status: 503 })),
  )
  renderWithProviders(
    <>
      <App />
      <ToSongTwo />
      <Back />
    </>,
    { route: '/search?song=1' },
  )
  await rows()
  fireEvent.click(screen.getByRole('button', { name: 'To song 2', hidden: true }))
  await waitFor(() => expect(screen.getByLabelText('address')).toHaveTextContent('?song=2'))
  fireEvent.change(screen.getByRole('combobox', { name: 'Song title or artist' }), { target: { value: 'unstored' } })
  fireEvent.click(await screen.findByRole('option', { name: /Unstored/ }))
  expect(await screen.findByText('The server is analysing other songs. Try again in a moment.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Go back', hidden: true }))
  await waitFor(() => expect(screen.queryByText('The server is analysing other songs. Try again in a moment.')).toBeNull())
  expect(await rows()).toHaveLength(10)
})
