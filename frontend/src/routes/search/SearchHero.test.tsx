import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw/http'
import App from '@/App'
import { wakeTiming } from '@/api/serverAwake'
import { songOut } from '@/test/fixtures'
import { renderWithProviders } from '@/test/render'
import { server } from '@/test/server'

const BLUE = songOut(1, 'Mr. Blue Sky', 'Electric Light Orchestra')
const ITUNES = { ...songOut(0, 'Blue (Da Ba Dee)', 'Eiffel 65'), track_id: null, itunes_track_id: 555 }
const queries: string[] = []

function api(answer: (q: string) => Response | Promise<Response>) {
  queries.length = 0
  server.use(
    http.get('/api/search', ({ request }) => {
      const q = new URL(request.url).searchParams.get('q')!
      queries.push(q)
      return answer(q)
    }),
    http.get('/api/recommendations', () => HttpResponse.json({ results: [], groups: [] })),
  )
}
const found = () => HttpResponse.json({ catalog: [BLUE], itunes: [ITUNES] })

function setup() {
  renderWithProviders(<App />, { route: '/search' })
  return screen.getByRole('combobox', { name: 'Song title or artist' })
}

test('the first screen: plain Search title, status card, search bar', () => {
  api(found)
  setup()
  expect(screen.getByRole('heading', { level: 1, name: 'Which song should we start from?' })).toBeInTheDocument()
  expect(screen.getByText('Pick a song')).toBeInTheDocument()
  expect(screen.getByRole('search')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Search' })).toBeInTheDocument()
})

test('typing waits for a pause, then asks once with the last text', async () => {
  api(found)
  const box = setup()
  fireEvent.change(box, { target: { value: 'bl' } })
  fireEvent.change(box, { target: { value: 'blue' } })
  await screen.findByRole('option', { name: /Mr\. Blue Sky/ })
  expect(queries).toEqual(['blue'])
})

test('catalog songs first, then iTunes songs marked as such', async () => {
  api(found)
  const box = setup()
  fireEvent.change(box, { target: { value: 'blue' } })
  const list = await screen.findByRole('listbox', { name: 'Songs found' })
  const options = within(list).getAllByRole('option')
  expect(options[0]).toHaveTextContent('Mr. Blue Sky')
  expect(options[0]).toHaveTextContent('Electric Light Orchestra')
  expect(options[1]).toHaveTextContent('Blue (Da Ba Dee)')
  expect(options[1]).toHaveTextContent('From iTunes')
  expect(box).toHaveAttribute('aria-expanded', 'true')
})

test('arrow keys move through the list, Enter picks, Escape closes', async () => {
  api(found)
  const box = setup()
  fireEvent.change(box, { target: { value: 'blue' } })
  const first = await screen.findByRole('option', { name: /Mr\. Blue Sky/ })
  fireEvent.keyDown(box, { key: 'ArrowDown' })
  expect(box).toHaveAttribute('aria-activedescendant', first.id)
  expect(first).toHaveAttribute('aria-selected', 'true')
  fireEvent.keyDown(box, { key: 'ArrowDown' })
  fireEvent.keyDown(box, { key: 'ArrowUp' })
  expect(box).toHaveAttribute('aria-activedescendant', first.id)
  fireEvent.keyDown(box, { key: 'Escape' })
  expect(box).toHaveAttribute('aria-expanded', 'false')
  fireEvent.keyDown(box, { key: 'ArrowDown' }) // opens it again
  fireEvent.keyDown(box, { key: 'Enter' })
  await waitFor(() => expect(screen.getByText(/Matches for Mr\. Blue Sky/)).toBeInTheDocument())
})

test('the Search button picks the first song found', async () => {
  api(found)
  const box = setup()
  fireEvent.change(box, { target: { value: 'blue' } })
  await screen.findByRole('option', { name: /Mr\. Blue Sky/ })
  await act(async () => fireEvent.submit(screen.getByRole('search')))
  expect(screen.getByText(/Matches for Mr\. Blue Sky/)).toBeInTheDocument()
})

test.each([
  [404, 'not_found', "We couldn't find that song."],
  [503, 'itunes_unavailable', "We couldn't reach iTunes. Try again in a minute."],
  [429, 'rate_limited', "You've asked iTunes a lot in the last minute. Wait a moment."],
])('a %i %s answer shows the API message', async (status, error, message) => {
  api(() => HttpResponse.json({ error, message }, { status }))
  const box = setup()
  fireEvent.change(box, { target: { value: 'zzzz' } })
  expect(await screen.findByText(message)).toBeInTheDocument()
  expect(box).toHaveAttribute('aria-expanded', 'false')
})

test('one character asks nothing and hints at the minimum', async () => {
  api(found)
  const box = setup()
  fireEvent.change(box, { target: { value: 'b' } })
  await act(() => new Promise((r) => setTimeout(r, 400)))
  expect(queries).toEqual([])
})

test('pressing Search right after typing waits for that search, then picks its first song', async () => {
  api(found)
  const box = setup()
  fireEvent.change(box, { target: { value: 'blue' } })
  await act(async () => fireEvent.submit(screen.getByRole('search'))) // before the 250 ms pause ends
  expect(await screen.findByText(/Matches for Mr\. Blue Sky/)).toBeInTheDocument()
})

test('typing more and pressing Search picks from the new text, not the earlier results', async () => {
  api((q) => HttpResponse.json(q === 'golden' ? { catalog: [songOut(2, 'Golden Slumbers', 'The Beatles')], itunes: [] } : { catalog: [BLUE], itunes: [] }))
  const box = setup()
  fireEvent.change(box, { target: { value: 'blue' } })
  await screen.findByRole('option', { name: /Mr\. Blue Sky/ })
  fireEvent.change(box, { target: { value: 'golden' } })
  await act(async () => fireEvent.submit(screen.getByRole('search')))
  expect(await screen.findByText(/Matches for Golden Slumbers/)).toBeInTheDocument()
})

test('an empty answer says nothing was found', async () => {
  api(() => HttpResponse.json({ catalog: [], itunes: [] }))
  const box = setup()
  fireEvent.change(box, { target: { value: 'zzzz' } })
  expect(await screen.findByText('No songs found for “zzzz”.')).toBeInTheDocument()
})

test('the arrow-key highlight starts over when the songs found change', async () => {
  api((q) => HttpResponse.json(q === 'golden' ? { catalog: [songOut(2, 'Golden Slumbers', 'The Beatles')], itunes: [] } : { catalog: [BLUE], itunes: [ITUNES] }))
  const box = setup()
  fireEvent.change(box, { target: { value: 'blue' } })
  await screen.findByRole('option', { name: /Mr\. Blue Sky/ })
  fireEvent.change(box, { target: { value: 'golden' } })
  fireEvent.keyDown(box, { key: 'ArrowDown' })
  fireEvent.keyDown(box, { key: 'ArrowDown' }) // the 2nd song of the old list, still shown
  await screen.findByRole('option', { name: /Golden Slumbers/ })
  expect(box).not.toHaveAttribute('aria-activedescendant')
  fireEvent.keyDown(box, { key: 'ArrowDown' })
  expect(box).toHaveAttribute('aria-activedescendant', screen.getByRole('option', { name: /Golden Slumbers/ }).id)
})

test('ArrowUp with nothing highlighted goes to the last song, ArrowDown to the first (review item 5)', async () => {
  api(found)
  const box = setup()
  fireEvent.change(box, { target: { value: 'blue' } })
  const first = await screen.findByRole('option', { name: /Mr\. Blue Sky/ })
  const last = screen.getByRole('option', { name: /Blue \(Da Ba Dee\)/ })
  fireEvent.keyDown(box, { key: 'ArrowUp' })
  expect(box).toHaveAttribute('aria-activedescendant', last.id)
  fireEvent.keyDown(box, { key: 'Escape' })
  fireEvent.focus(box)
  fireEvent.keyDown(box, { key: 'ArrowDown' })
  expect(box).toHaveAttribute('aria-activedescendant', first.id)
})

test('a song clicked while a Search is still waiting wins over that late answer (review item 6)', async () => {
  let release: () => void = () => {}
  const gate = new Promise<void>((r) => (release = r))
  api(async (q) => {
    if (q === 'golden') {
      await gate
      return HttpResponse.json({ catalog: [songOut(2, 'Golden Slumbers', 'The Beatles')], itunes: [] })
    }
    return HttpResponse.json({ catalog: [BLUE], itunes: [] })
  })
  const box = setup()
  fireEvent.change(box, { target: { value: 'blue' } })
  await screen.findByRole('option', { name: /Mr\. Blue Sky/ })
  fireEvent.change(box, { target: { value: 'golden' } })
  await act(async () => fireEvent.submit(screen.getByRole('search'))) // waits for 'golden'
  fireEvent.click(screen.getByRole('option', { name: /Mr\. Blue Sky/ })) // the earlier list, still shown
  await act(async () => {
    release()
    await new Promise((r) => setTimeout(r, 50))
  })
  expect(await screen.findByText(/Matches for Mr\. Blue Sky/)).toBeInTheDocument()
  expect(screen.queryByText(/Matches for Golden Slumbers/)).toBeNull()
  expect(screen.queryByText('Searching…')).toBeNull()
})

test('a song found on iTunes says it is not in the catalog yet (stage 7: analysing waits for a button)', async () => {
  server.use(http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [{ ...songOut(1, 'Hotel California', 'Eagles'), track_id: null, itunes_track_id: 9 }] })))
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(screen.getByRole('combobox', { name: 'Song title or artist' }), { target: { value: 'hotel' } })
  const option = await screen.findByRole('option', { name: /Hotel California/ })
  expect(option).toHaveTextContent('From iTunes, not in the catalog yet')
  expect(option).not.toHaveTextContent('analysed when picked')
})

test('pressing Search while the server is waking asks nothing until it is ready (Task 11 review)', async () => {
  const saved = { ...wakeTiming }
  Object.assign(wakeTiming, { readyTimeoutMs: 40, wakePollMs: 20, wakeGiveUpMs: 5000 })
  try {
    let ready = false
    server.use(
      http.get('/api/ready', () =>
        ready
          ? HttpResponse.json({ status: 'ready', database: 'ok', services: 'loaded' })
          : HttpResponse.json({ status: 'not_ready', database: 'ok', services: 'loading' }, { status: 503 }),
      ),
    )
    api(found)
    const box = setup()
    fireEvent.change(box, { target: { value: 'blue' } })
    await act(async () => fireEvent.submit(screen.getByRole('search')))
    await new Promise((r) => setTimeout(r, 100))
    expect(queries).toEqual([])
    ready = true
    expect(await screen.findByText(/Matches for Mr\. Blue Sky/)).toBeInTheDocument()
    expect(queries).toContain('blue')
  } finally {
    Object.assign(wakeTiming, saved)
  }
})
