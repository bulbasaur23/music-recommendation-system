import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw/http'
import { useLocation, useNavigate, useNavigationType } from 'react-router'
import App from '@/App'
import { mapOut, profileOut, recommendationsOut, songOut } from '@/test/fixtures'
import { renderWithProviders } from '@/test/render'
import { audioFile, sendFormDataLikeNode } from '@/test/files'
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
/** Stage 7: a picked song that isn't in the catalog waits for this button. */
async function analyseChosen() {
  fireEvent.click(await screen.findByRole('button', { name: 'Analyse this song (about 10 s)' }))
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
  await analyseChosen() // stage 7: a song that needs analysing asks first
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
  await analyseChosen() // stage 7: a song that needs analysing asks first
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
  await analyseChosen() // stage 7: a song that needs analysing asks first
  expect(await screen.findByText('The server is busy analysing other songs. Try again in a minute.')).toBeInTheDocument()
  expect(calls).toBe(4) // asked, then retried 3 times
  fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
  await waitFor(() => expect(calls).toBe(8))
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
  await analyseChosen() // stage 7: a song that needs analysing asks first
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
  await analyseChosen() // stage 7: a song that needs analysing asks first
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
  fireEvent.click(within(dialog).getByRole('tab', { name: 'Comparison' })) // "Why they match" opens first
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
  await analyseChosen() // stage 7: a song that needs analysing asks first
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
  await analyseChosen() // stage 7: a song that needs analysing asks first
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
  await analyseChosen() // stage 7: a song that needs analysing asks first
  expect(await screen.findByText('The server is busy analysing other songs. Try again in a minute.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Go back', hidden: true }))
  await waitFor(() => expect(screen.queryByText('The server is busy analysing other songs. Try again in a minute.')).toBeNull())
  expect(await rows()).toHaveLength(10)
})

// --- Uploads (Task 10 stage 5) ---
const fileInput = () => document.querySelector<HTMLInputElement>('input[type="file"]')!
const UPLOAD_TEN = { ...TEN, query: null }

function uploadApi(answers: Array<() => Response> = [() => HttpResponse.json({ track_id: null, analysis_id: 'up1', song: null, stored: false })]) {
  let n = 0
  const posts: string[] = []
  server.use(
    http.post('/api/analyze/upload', async ({ request }) => {
      posts.push(await request.text())
      return answers[Math.min(n++, answers.length - 1)]()
    }),
  )
  return posts
}

test('uploading a file: analysing, then its matches, with a status that says the link cannot be shared', async () => {
  await sendFormDataLikeNode()
  api((url) => HttpResponse.json(url.searchParams.get('analysis_id') === 'up1' ? UPLOAD_TEN : TEN))
  let release: () => void = () => {}
  const gate = new Promise<void>((r) => (release = r))
  server.use(
    http.post('/api/analyze/upload', async () => {
      await gate
      return HttpResponse.json({ track_id: null, analysis_id: 'up1', song: null, stored: false })
    }),
  )
  renderWithProviders(
    <>
      <App />
      <ShowKey />
    </>,
    { route: '/search' },
  )
  fireEvent.change(fileInput(), { target: { files: [audioFile('My Demo.mp3')] } })
  expect(await screen.findByText('Listening… analysing your file.', { selector: '.seek-status strong' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Analysing…' })).toBeDisabled()
  await act(async () => release())
  expect(await screen.findByText('Matches for My Demo')).toBeInTheDocument()
  expect(screen.getByText("Your upload isn't kept, so this page's link can't be shared.")).toBeInTheDocument()
  expect(await rows()).toHaveLength(10)
  expect(recUrls.at(-1)!.searchParams.get('analysis_id')).toBe('up1')
  expect(window.location.search).not.toContain('song=')
})

test('an uploaded song opens the sheet as "Your upload"', async () => {
  await sendFormDataLikeNode()
  uploadApi()
  api((url) => HttpResponse.json(url.searchParams.get('analysis_id') ? { ...UPLOAD_TEN, query_profile: profileOut() } : TEN))
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(fileInput(), { target: { files: [audioFile('My Demo.wav')] } })
  const first = (await rows())[0]
  fireEvent.click(within(first).getAllByRole('button')[0])
  const dialog = await screen.findByRole('dialog')
  expect(within(dialog).getByText('Your upload')).toBeInTheDocument()
  expect(within(dialog).getAllByText('My Demo').length).toBeGreaterThan(0)
})

test('busy twice, then analysed: retried without asking, three requests in all', async () => {
  await sendFormDataLikeNode()
  const busy = () => HttpResponse.json({ error: 'busy', message: 'x' }, { status: 503 })
  const posts = uploadApi([busy, busy, () => HttpResponse.json({ track_id: null, analysis_id: 'up1', song: null, stored: false })])
  api(() => HttpResponse.json(UPLOAD_TEN))
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(fileInput(), { target: { files: [audioFile('a.mp3')] } })
  expect(await rows()).toHaveLength(10)
  expect(posts).toHaveLength(3)
})

test('busy four times: the busy message after the fourth request', async () => {
  await sendFormDataLikeNode()
  const posts = uploadApi([() => HttpResponse.json({ error: 'busy', message: 'x' }, { status: 503 })])
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(fileInput(), { target: { files: [audioFile('a.mp3')] } })
  expect(await screen.findByText('The server is busy analysing other songs. Try again in a minute.')).toBeInTheDocument()
  expect(posts).toHaveLength(4)
})

test.each([
  [429, 'rate_limited', "That's a lot of songs at once. Wait a minute and retry.", "That's a lot of songs at once. Wait a minute and retry."],
  [413, 'too_large', 'That file is too big.', 'That file is over 25 MB. Try a shorter clip or an MP3.'],
  [422, 'bad_audio', "We couldn't read that file as audio. Try an MP3 or M4A.", "We couldn't read that file as audio. Try an MP3 or M4A."],
])('a %i %s answer is shown at once, never retried', async (status, error, message, shown) => {
  await sendFormDataLikeNode()
  const posts = uploadApi([() => HttpResponse.json({ error, message }, { status })])
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(fileInput(), { target: { files: [audioFile('a.mp3')] } })
  expect(await screen.findByText(shown)).toBeInTheDocument()
  expect(posts).toHaveLength(1)
})

test('a file over 25 MB is refused in the browser and never sent', async () => {
  const posts = uploadApi()
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(fileInput(), { target: { files: [audioFile('huge.wav', 26 * 1024 * 1024)] } })
  expect(await screen.findByText('That file is over 25 MB. Try a shorter clip or an MP3.')).toBeInTheDocument()
  expect(posts).toHaveLength(0)
})

test('Back after an upload shows the previous song; Forward shows the upload again', async () => {
  await sendFormDataLikeNode()
  uploadApi()
  api((url) => HttpResponse.json(url.searchParams.get('analysis_id') ? { ...UPLOAD_TEN, results: TEN.results.slice(0, 3) } : TEN))
  function Forward() {
    const navigate = useNavigate()
    return (
      <button type="button" onClick={() => navigate(1)}>
        Go forward
      </button>
    )
  }
  renderWithProviders(
    <>
      <App />
      <Back />
      <Forward />
    </>,
    { route: '/search?song=1' },
  )
  expect(await rows()).toHaveLength(10)
  fireEvent.change(fileInput(), { target: { files: [audioFile('My Demo.mp3')] } })
  await waitFor(async () => expect(await rows()).toHaveLength(3))
  fireEvent.click(screen.getByRole('button', { name: 'Go back' }))
  await waitFor(async () => expect(await rows()).toHaveLength(10))
  expect(screen.getByText('Matches for Mr. Blue Sky by Electric Light Orchestra')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Go forward' }))
  await waitFor(async () => expect(await rows()).toHaveLength(3))
  expect(screen.getByText('Matches for My Demo')).toBeInTheDocument()
})

test('an expired upload asks for the file again, with no Analyse again button', async () => {
  await sendFormDataLikeNode()
  uploadApi()
  api((url) =>
    url.searchParams.get('analysis_id')
      ? HttpResponse.json({ error: 'expired', message: 'That analysis has expired. Analyse the song again.' }, { status: 404 })
      : HttpResponse.json(TEN),
  )
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(fileInput(), { target: { files: [audioFile('a.mp3')] } })
  expect(await screen.findByText('This upload has expired. Upload the file again to see its matches.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Analyse again' })).toBeNull()
})

// --- Songs to try and the catalog size (Task 10 stage 5) ---
const TOUR_MAP = mapOut(
  Array.from({ length: 9 }, (_, i) => ({ id: 100 + i, x: i / 10, y: i / 10, nearest: null, title: `Tour ${i}`, artist: `Band ${i}`, genre: 'Pop', tour: i !== 1 })),
  12345,
)

test('before a song is picked: songs to try from the tour, and one opens its matches', async () => {
  api()
  server.use(http.get('/api/map', () => HttpResponse.json(TOUR_MAP)))
  renderWithProviders(
    <>
      <App />
      <ToSongTwo />
    </>,
    { route: '/search' },
  )
  const group = await screen.findByRole('group', { name: 'Songs to try' })
  const buttons = within(group).getAllByRole('button')
  expect(buttons.map((b) => b.textContent)).toEqual(['Tour 0 · Band 0', 'Tour 2 · Band 2', 'Tour 3 · Band 3', 'Tour 4 · Band 4', 'Tour 5 · Band 5', 'Tour 6 · Band 6'])
  fireEvent.click(buttons[1])
  await waitFor(() => expect(screen.getByLabelText('address')).toHaveTextContent('?song=102'))
  expect(screen.queryByRole('group', { name: 'Songs to try' })).toBeNull()
})

test('no tour songs (or no map): no songs to try', async () => {
  api()
  server.use(http.get('/api/map', () => HttpResponse.json(mapOut([{ id: 1, x: 0, y: 0, nearest: null, title: 'A', artist: 'B', genre: null }]))))
  renderWithProviders(<App />, { route: '/search' })
  await screen.findByText(/Search 1 song:/)
  expect(screen.queryByRole('group', { name: 'Songs to try' })).toBeNull()
})

test('the first screen says how many songs can be searched, and what they are', async () => {
  api()
  server.use(http.get('/api/map', () => HttpResponse.json(TOUR_MAP)))
  renderWithProviders(<App />, { route: '/search' })
  expect(
    await screen.findByText(
      "Search 12,345 songs: English-language songs from the charts of six English-speaking stores, famous artists' catalogues and songs visitors have added.",
    ),
  ).toBeInTheDocument()
  expect(screen.getByText('Pick a song')).toBeInTheDocument()
})

test('while the map is missing, the same words without the count', async () => {
  api()
  server.use(http.get('/api/map', () => HttpResponse.json({ error: 'unavailable', message: 'x' }, { status: 503 })))
  renderWithProviders(<App />, { route: '/search' })
  expect(
    await screen.findByText(
      "Search English-language songs from the charts of six English-speaking stores, famous artists' catalogues and songs visitors have added.",
    ),
  ).toBeInTheDocument()
})

test('the page scrolls to the matches once they are on the page, not while they load (stage 5 browser pass)', async () => {
  let release: () => void = () => {}
  const gate = new Promise<void>((r) => (release = r))
  api(async () => {
    await gate
    return HttpResponse.json(TEN)
  })
  server.use(http.get('/api/map', () => HttpResponse.json(TOUR_MAP)))
  const seen: string[] = []
  const into = vi.fn(function (this: Element) {
    seen.push(document.querySelectorAll('.recommendations-list > li').length ? 'matches shown' : 'still loading')
  })
  const original = Element.prototype.scrollIntoView
  Element.prototype.scrollIntoView = into
  try {
    renderWithProviders(<App />, { route: '/search' })
    const group = await screen.findByRole('group', { name: 'Songs to try' })
    fireEvent.click(within(group).getAllByRole('button')[0])
    await act(() => new Promise((r) => setTimeout(r, 30)))
    expect(seen).toEqual([]) // nothing yet: the matches are still loading
    await act(async () => release())
    await waitFor(() => expect(seen).toEqual(['matches shown']))
  } finally {
    Element.prototype.scrollIntoView = original
  }
})

test('final review: a refused file replaces an earlier upload error under the bar', async () => {
  await sendFormDataLikeNode()
  uploadApi([() => HttpResponse.json({ error: 'bad_audio', message: "We couldn't read that file as audio. Try an MP3 or M4A." }, { status: 422 })])
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(fileInput(), { target: { files: [audioFile('broken.mp3')] } })
  expect(await screen.findByText("We couldn't read that file as audio. Try an MP3 or M4A.")).toBeInTheDocument()
  fireEvent.change(fileInput(), { target: { files: [audioFile('huge.wav', 26 * 1024 * 1024)] } })
  expect(await screen.findByText('That file is over 25 MB. Try a shorter clip or an MP3.')).toBeInTheDocument()
  expect(screen.queryByText("We couldn't read that file as audio. Try an MP3 or M4A.")).toBeNull()
})

test('final review: a file that is sent clears an earlier refusal', async () => {
  await sendFormDataLikeNode()
  uploadApi()
  api(() => HttpResponse.json(UPLOAD_TEN))
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(fileInput(), { target: { files: [audioFile('huge.wav', 26 * 1024 * 1024)] } })
  expect(await screen.findByText('That file is over 25 MB. Try a shorter clip or an MP3.')).toBeInTheDocument()
  fireEvent.change(fileInput(), { target: { files: [audioFile('ok.mp3')] } })
  await waitFor(() => expect(screen.queryByText('That file is over 25 MB. Try a shorter clip or an MP3.')).toBeNull())
  expect(await rows()).toHaveLength(10)
})

test('final review: an upload\'s map tab says uploads are not placed on the map', async () => {
  await sendFormDataLikeNode()
  uploadApi()
  api((url) => HttpResponse.json(url.searchParams.get('analysis_id') ? { ...UPLOAD_TEN, query_profile: profileOut() } : TEN))
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(fileInput(), { target: { files: [audioFile('My Demo.wav')] } })
  fireEvent.click(within((await rows())[0]).getAllByRole('button')[0])
  const dialog = await screen.findByRole('dialog')
  fireEvent.click(within(dialog).getByRole('tab', { name: 'Map' }))
  expect(within(dialog).getByText("Uploads aren't placed on the map, so only the match's place is known.")).toBeInTheDocument()
  expect(within(dialog).queryByText(/isn't on the map yet/)).toBeNull()
})

// Stage 6: the home page's search box hands its text over as ?q=
function WhereNow() {
  const { pathname, search } = useLocation()
  return <output data-testid="where-now" data-nav={useNavigationType()}>{pathname + search}</output>
}

test('/search?q=blue: the box holds the text and the songs found open, from one search', async () => {
  let searches = 0
  server.use(
    http.get('/api/search', () => {
      searches++
      return HttpResponse.json({ catalog: [BLUE], itunes: [] })
    }),
  )
  renderWithProviders(<App />, { route: '/search?q=blue' })
  expect(screen.getByRole('combobox', { name: 'Song title or artist' })).toHaveValue('blue')
  const list = await screen.findByRole('listbox', { name: 'Songs found' })
  expect(within(list).getByText('Mr. Blue Sky')).toBeInTheDocument()
  await new Promise((r) => setTimeout(r, 400))
  expect(searches).toBe(1)
})

test('q leaves the address once used, replacing the entry instead of adding one', async () => {
  server.use(http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [] })))
  renderWithProviders(
    <>
      <App />
      <WhereNow />
    </>,
    { route: '/search?q=blue' },
  )
  await waitFor(() => expect(screen.getByTestId('where-now')).toHaveTextContent(/^\/search$/))
  expect(screen.getByTestId('where-now')).toHaveAttribute('data-nav', 'REPLACE')
  expect(screen.getByRole('combobox', { name: 'Song title or artist' })).toHaveValue('blue')
})

test("/search?song=1&q=x: song 1's matches, and the box holds x", async () => {
  api()
  server.use(http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [] })))
  renderWithProviders(<App />, { route: '/search?song=1&q=x' })
  expect(await rows()).toHaveLength(10)
  expect(screen.getByRole('combobox', { name: 'Song title or artist' })).toHaveValue('x')
})

// Stage 6: no template chrome on the search page
test('the title has one sentence beside it, as a status line, and no label above it', async () => {
  server.use(http.get('/api/map', () => HttpResponse.json(mapOut([], 12345))))
  renderWithProviders(<App />, { route: '/search' })
  expect(screen.queryByText('Search the catalog')).toBeNull()
  const status = screen.getByText('Pick a song').closest('p')!
  expect(status).toHaveAttribute('role', 'status')
  expect(document.querySelector('.seek-status-card')).toBeNull()
})

test('the matches sit on paper under a staff of ten notes; picking a note goes to that row', async () => {
  api()
  renderWithProviders(<App />, { route: '/search?song=1' })
  const list = await rows()
  const staff = screen.getByRole('group', { name: 'The ten closest matches' })
  const notes = within(staff).getAllByRole('button')
  expect(notes).toHaveLength(10)
  fireEvent.click(notes[2])
  expect(within(list[2]).getAllByRole('button')[0]).toHaveFocus()
  expect(document.getElementById('results')).toHaveClass('paper')
})

test('rows are plain: no dial, no spinning record, no 01-style numbers', async () => {
  api()
  const { container } = renderWithProviders(<App />, { route: '/search?song=1' })
  await rows()
  expect(container.querySelector('.vu-dial, .vinyl-disc, .sleeve-vinyl-record, .rec-index, .ambient-glow')).toBeNull()
  expect(document.getElementById('results')!.textContent).not.toMatch(/\b0[1-9]\./)
})

test('a row card has a plain Apple Music link, no pill (stage 6)', async () => {
  api()
  const { container } = renderWithProviders(<App />, { route: '/search?song=1' })
  await rows()
  expect(container.querySelector('#results .folio-tag, #results .folio-catalog-stamp')).toBeNull()
})

test('no decorative clef or note glyphs in the search bar (review #12)', () => {
  renderWithProviders(<App />, { route: '/search' })
  const bar = screen.getByRole('search')
  expect(bar.textContent).not.toMatch(/[\u{1D11E}\u266B\u266A]/u)
})

test('after the ?q= handover the box has focus, so clicking away closes the list (review #4)', async () => {
  server.use(http.get('/api/search', () => HttpResponse.json({ catalog: [BLUE], itunes: [] })))
  renderWithProviders(<App />, { route: '/search?q=blue' })
  const box = screen.getByRole('combobox', { name: 'Song title or artist' })
  await screen.findByRole('listbox', { name: 'Songs found' })
  expect(box).toHaveFocus()
  fireEvent.blur(box)
  expect(screen.queryByRole('listbox', { name: 'Songs found' })).toBeNull()
})


// Stage 7: picking a suggestion fills the box; a song that needs analysing asks first
const box = () => screen.getByRole<HTMLInputElement>('combobox', { name: 'Song title or artist' })

test('picking a catalog song fills the box with its title and artist, and shows its matches', async () => {
  api()
  server.use(http.get('/api/search', () => HttpResponse.json({ catalog: [BLUE], itunes: [] })))
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(box(), { target: { value: 'blue sky' } })
  fireEvent.click(await screen.findByRole('option', { name: /Mr\. Blue Sky/ }))
  expect(box().value).toBe('Mr. Blue Sky, Electric Light Orchestra')
  expect(await rows()).toHaveLength(10)
  expect(screen.queryByRole('listbox')).toBeNull()
})

test('picking a song not in the catalog fills the box and sends nothing until "Analyse this song"', async () => {
  api()
  const posts: string[] = []
  server.use(
    http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [{ ...BLUE, track_id: null, itunes_track_id: 555 }] })),
    http.post('/api/analyze/itunes/:id', ({ params }) => (posts.push(String(params.id)), HttpResponse.json({ track_id: 1, analysis_id: null, song: BLUE, stored: true }))),
  )
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(box(), { target: { value: 'blue sky' } })
  fireEvent.click(await screen.findByRole('option', { name: /Mr\. Blue Sky/ }))
  expect(box().value).toBe('Mr. Blue Sky, Electric Light Orchestra')
  const go = await screen.findByRole('button', { name: 'Analyse this song (about 10 s)' })
  // two live regions now: this note and the server's waking banner (Task 11)
  expect(screen.getAllByRole('status').some((s) => s.textContent?.includes("Mr. Blue Sky isn't in the catalog yet"))).toBe(true)
  await new Promise((r) => setTimeout(r, 50))
  expect(posts).toEqual([])
  fireEvent.click(go)
  expect(await rows()).toHaveLength(10)
  expect(posts).toEqual(['555'])
})

test('typing again drops the choice, and a late analysis for it does not change the page', async () => {
  let finish: (r: Response) => void = () => {}
  api()
  server.use(
    http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [UNSTORED] })),
    http.post('/api/analyze/itunes/:id', () => new Promise<Response>((resolve) => (finish = resolve))),
  )
  renderWithProviders(
    <>
      <App />
      <WhereNow />
    </>,
    { route: '/search' },
  )
  fireEvent.change(box(), { target: { value: 'unstored' } })
  fireEvent.click(await screen.findByRole('option', { name: /Unstored/ }))
  await analyseChosen()
  expect(await screen.findByText('Analysing the song…')).toBeInTheDocument()
  fireEvent.change(box(), { target: { value: 'something else' } })
  expect(screen.queryByRole('button', { name: 'Analyse this song (about 10 s)' })).toBeNull()
  expect(screen.queryByText('Analysing the song…')).toBeNull()
  await act(async () => finish(HttpResponse.json({ track_id: 9, analysis_id: null, song: { ...UNSTORED, track_id: 9 }, stored: true })))
  await new Promise((r) => setTimeout(r, 50))
  expect(screen.getByTestId('where-now')).toHaveTextContent(/^\/search$/)
  expect(screen.getByText('Pick a song')).toBeInTheDocument() // the status line, back to before the pick
})

test('typing after picking a song that needs analysing removes its button', async () => {
  api()
  server.use(http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [UNSTORED] })))
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(box(), { target: { value: 'unstored' } })
  fireEvent.click(await screen.findByRole('option', { name: /Unstored/ }))
  await screen.findByRole('button', { name: 'Analyse this song (about 10 s)' })
  fireEvent.change(box(), { target: { value: 'unstored x' } })
  expect(screen.queryByRole('button', { name: 'Analyse this song (about 10 s)' })).toBeNull()
})


// Stage 7: the box listens while a song or a file is being analysed
const bar = () => document.querySelector('.seek-pill-bar')!

test('while a song is analysed the bar listens and the status says so first; the answer stops it', async () => {
  let finish: (r: Response) => void = () => {}
  api()
  server.use(
    http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [UNSTORED] })),
    http.post('/api/analyze/itunes/:id', () => new Promise<Response>((resolve) => (finish = resolve))),
  )
  renderWithProviders(<App />, { route: '/search' })
  expect(bar()).not.toHaveAttribute('data-listening', 'true')
  fireEvent.change(box(), { target: { value: 'unstored' } })
  fireEvent.click(await screen.findByRole('option', { name: /Unstored/ }))
  await analyseChosen()
  await waitFor(() => expect(bar()).toHaveAttribute('data-listening', 'true'))
  expect(document.querySelector('.seek-status')!.textContent).toMatch(/^Listening…/)
  await act(async () => finish(HttpResponse.json({ track_id: 1, analysis_id: null, song: BLUE, stored: true })))
  expect(await rows()).toHaveLength(10)
  expect(bar()).not.toHaveAttribute('data-listening', 'true')
})

test('while a file is analysed the bar listens too', async () => {
  await sendFormDataLikeNode()
  api((url) => HttpResponse.json(url.searchParams.get('analysis_id') === 'up1' ? UPLOAD_TEN : TEN))
  let release: () => void = () => {}
  const gate = new Promise<void>((r) => (release = r))
  server.use(
    http.post('/api/analyze/upload', async () => {
      await gate
      return HttpResponse.json({ track_id: null, analysis_id: 'up1', song: null, stored: false })
    }),
  )
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(fileInput(), { target: { files: [audioFile('song.mp3')] } })
  await waitFor(() => expect(bar()).toHaveAttribute('data-listening', 'true'))
  expect(document.querySelector('.seek-status')!.textContent).toMatch(/^Listening…/)
  await act(async () => release())
  expect(await rows()).toHaveLength(10)
  expect(bar()).not.toHaveAttribute('data-listening', 'true')
})

test('arriving from "Find a song" (link state focusSearch) puts focus in the box', async () => {
  api()
  renderWithProviders(<App />, { route: { pathname: '/search', state: { focusSearch: true } } })
  await waitFor(() => expect(box()).toHaveFocus())
})

test('arriving any other way leaves focus alone', async () => {
  api()
  renderWithProviders(<App />, { route: '/search' })
  await new Promise((r) => setTimeout(r, 30))
  expect(box()).not.toHaveFocus()
})


// --- Final review (stage 7) ---
test('review #2: a song waiting for "Analyse this song" goes when a song to try is opened', async () => {
  api()
  server.use(
    http.get('/api/map', () => HttpResponse.json(TOUR_MAP)),
    http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [UNSTORED] })),
  )
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(box(), { target: { value: 'unstored' } })
  fireEvent.click(await screen.findByRole('option', { name: /Unstored/ }))
  await screen.findByRole('button', { name: 'Analyse this song (about 10 s)' })
  fireEvent.click(await screen.findByRole('button', { name: /Tour 0/ }))
  expect(await rows()).toHaveLength(10)
  expect(screen.queryByRole('button', { name: 'Analyse this song (about 10 s)' })).toBeNull()
  expect(screen.queryByText(/isn't in the catalog yet/)).toBeNull()
})

test('review #2: a song waiting for "Analyse this song" goes when a file is uploaded', async () => {
  await sendFormDataLikeNode()
  api((url) => HttpResponse.json(url.searchParams.get('analysis_id') === 'up1' ? UPLOAD_TEN : TEN))
  uploadApi()
  server.use(http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [UNSTORED] })))
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(box(), { target: { value: 'unstored' } })
  fireEvent.click(await screen.findByRole('option', { name: /Unstored/ }))
  await screen.findByRole('button', { name: 'Analyse this song (about 10 s)' })
  fireEvent.change(fileInput(), { target: { files: [audioFile('song.mp3')] } })
  expect(await rows()).toHaveLength(10)
  expect(screen.queryByRole('button', { name: 'Analyse this song (about 10 s)' })).toBeNull()
})

test('review #3: filling the box after a pick sends no second search, and Enter keeps the choice', async () => {
  api()
  const asked: string[] = []
  server.use(
    http.get('/api/search', ({ request }) => {
      asked.push(new URL(request.url).searchParams.get('q') ?? '')
      return HttpResponse.json({ catalog: [], itunes: [UNSTORED] })
    }),
  )
  renderWithProviders(
    <>
      <App />
      <WhereNow />
    </>,
    { route: '/search' },
  )
  fireEvent.change(box(), { target: { value: 'unstored' } })
  fireEvent.click(await screen.findByRole('option', { name: /Unstored/ }))
  await screen.findByRole('button', { name: 'Analyse this song (about 10 s)' })
  await new Promise((r) => setTimeout(r, 400)) // past the debounce
  expect(asked).toEqual(['unstored'])
  fireEvent.submit(box().closest('form')!)
  await new Promise((r) => setTimeout(r, 50))
  expect(screen.getByTestId('where-now')).toHaveTextContent(/^\/search$/)
  expect(screen.getByRole('button', { name: 'Analyse this song (about 10 s)' })).toBeInTheDocument()
  expect(asked).toEqual(['unstored'])
})

test('review #10: after pressing "Analyse this song" focus goes back to the search box', async () => {
  api()
  server.use(
    http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [UNSTORED] })),
    http.post('/api/analyze/itunes/:id', () => new Promise<Response>(() => {})),
  )
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(box(), { target: { value: 'unstored' } })
  fireEvent.click(await screen.findByRole('option', { name: /Unstored/ }))
  const go = await screen.findByRole('button', { name: 'Analyse this song (about 10 s)' })
  go.focus()
  fireEvent.click(go)
  await waitFor(() => expect(box()).toHaveFocus())
})
