import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw/http'
import { useLocation } from 'react-router'
import { playheadTiming } from '@/components/usePlayhead'
import { MAP_CAPTION } from '@/map/caption'
import { REDUCED_MOTION } from '@/site/useMediaQuery'
import { BLUE_SKY_MATCHES, FOUR_SONGS, mapOut, TEN_MATCHES } from '@/test/fixtures'
import { renderWithProviders } from '@/test/render'
import { server } from '@/test/server'
import { setMatchMedia } from '@/test/setup'
import HomePage from './HomePage'

const urls: URL[] = []
function api(map: unknown = FOUR_SONGS, recs: unknown = TEN_MATCHES, mapStatus = 200) {
  urls.length = 0
  server.use(
    http.get('/api/map', () => HttpResponse.json(map as object, { status: mapStatus })),
    http.get('/api/recommendations', ({ request }) => {
      urls.push(new URL(request.url))
      return HttpResponse.json(recs as object)
    }),
  )
}
function Where() {
  const { pathname, search, state } = useLocation()
  return (
    <output data-testid="where" data-state={JSON.stringify(state ?? null)}>
      {pathname + search}
    </output>
  )
}
const page = () =>
  renderWithProviders(
    <>
      <HomePage />
      <Where />
    </>,
  )
const frame = () => screen.getByRole('region', { name: 'Example match' })

const STEP = playheadTiming.stepMs
afterEach(() => {
  playheadTiming.stepMs = STEP
  setMatchMedia({})
})

test('the opening: one headline, one sentence, no search box, and "Find a song" to the search page (stage 7)', async () => {
  api()
  page()
  expect(screen.getByRole('heading', { level: 1, name: 'Find songs that sound alike.' })).toBeInTheDocument()
  expect(screen.getByText('Search a song or upload a file. Segue measures how it sounds and finds the ten closest songs in the catalog.')).toBeInTheDocument()
  expect(screen.queryByRole('search')).toBeNull()
  expect(screen.queryByRole('searchbox')).toBeNull()
  const go = screen.getByRole('link', { name: 'Find a song' })
  expect(go).toHaveAttribute('href', '/search')
  await userEvent.click(go)
  expect(screen.getByTestId('where')).toHaveTextContent(/^\/search$/)
  expect(screen.getByTestId('where')).toHaveAttribute('data-state', JSON.stringify({ focusSearch: true }))
})

test('the frame shows the closest match and its strongest part; the staff shows all ten', async () => {
  api()
  page()
  expect(await within(await screen.findByRole('region', { name: 'Example match' })).findByText('Golden Slumbers')).toBeInTheDocument()
  expect(within(frame()).getByText('The Beatles')).toBeInTheDocument()
  expect(within(frame()).getByText('45%')).toBeInTheDocument()
  expect(within(frame()).getByText(/Most alike in dynamics/)).toBeInTheDocument()
  const staff = screen.getByRole('group', { name: 'The ten closest matches for Mr. Blue Sky' })
  expect(within(staff).getAllByRole('button')).toHaveLength(10)
})

test('the playhead moves on to the 2nd match; picking a note shows that one and pauses', async () => {
  playheadTiming.stepMs = 40
  api()
  page()
  expect(await within(await screen.findByRole('region', { name: 'Example match' })).findByText('Be Her')).toBeInTheDocument()
  const staff = screen.getByRole('group', { name: /ten closest matches/ })
  await userEvent.click(within(staff).getAllByRole('button')[6])
  expect(within(frame()).getByText('September')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Play' })).toBeInTheDocument()
  await new Promise((r) => setTimeout(r, 150))
  expect(within(frame()).getByText('September')).toBeInTheDocument()
})

test('Pause stops the playhead; Play starts it again', async () => {
  playheadTiming.stepMs = 40
  api()
  page()
  await userEvent.click(await screen.findByRole('button', { name: 'Pause' }))
  const shown = within(frame()).getByRole('heading', { level: 2 }).textContent
  await new Promise((r) => setTimeout(r, 150))
  expect(within(frame()).getByRole('heading', { level: 2 })).toHaveTextContent(shown!)
  await userEvent.click(screen.getByRole('button', { name: 'Play' }))
  expect(screen.getByRole('button', { name: 'Pause' })).toBeInTheDocument()
})

test('under reduced motion the closest match stays still, with a Play button', async () => {
  setMatchMedia({ [REDUCED_MOTION]: true })
  playheadTiming.stepMs = 40
  api()
  page()
  expect(await within(await screen.findByRole('region', { name: 'Example match' })).findByText('Golden Slumbers')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Play' })).toBeInTheDocument()
  await new Promise((r) => setTimeout(r, 150))
  expect(within(frame()).getByText('Golden Slumbers')).toBeInTheDocument()
})

test('the example asks for ten matches without counting as use', async () => {
  api()
  page()
  await screen.findByRole('region', { name: 'Example match' })
  await within(frame()).findByText('Golden Slumbers')
  expect(urls[0].searchParams.get('touch')).toBe('false')
  expect(urls[0].searchParams.get('k')).toBe('10')
})

test('eight sections, in order', async () => {
  api()
  const { container } = page()
  await screen.findByRole('region', { name: 'Example match' })
  expect(Array.from(container.querySelectorAll('main > section, main > div > section'), (s) => s.id)).toEqual([
    'opening', 'how', 'parts', 'why', 'map', 'catalog', 'upload', 'limits',
  ])
})


test('the six parts, each in plain words with a value measured from the example song', async () => {
  api()
  page()
  const parts = screen.getByRole('region', { name: 'The six parts, in plain words' })
  expect(within(parts).getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual([
    'Timbre', 'Rhythm', 'Harmony', 'Dynamics', 'Genre', 'Overall sound',
  ])
  expect(within(parts).getByText('Tempo, and how strong and regular the beat is.')).toBeInTheDocument()
  expect(await within(parts).findByText('Mr. Blue Sky: 118 BPM, faster than 61% of the catalog.')).toBeInTheDocument()
  expect(within(parts).getByText('Mr. Blue Sky: in G major.')).toBeInTheDocument()
})

test('why a match matches: the explanation for the pair, and the full comparison one click away', async () => {
  api()
  page()
  const why = screen.getByRole('region', { name: 'Why a match matches' })
  expect(await within(why).findByText(/Closest match: 45% overall/)).toBeInTheDocument()
  await userEvent.click(within(why).getByRole('button', { name: 'Compare these two' }))
  expect(screen.getByRole('dialog')).toBeInTheDocument()
})

test('the song map with its caption', async () => {
  api()
  page()
  const map = screen.getByRole('region', { name: 'The song map' })
  expect(await within(map).findByRole('img', { name: /Mr\. Blue Sky and its ten closest matches/ })).toBeInTheDocument()
  expect(within(map).getByText(MAP_CAPTION)).toBeInTheDocument()
})

test('the catalog: its real size and what is in it', async () => {
  api(mapOut([{ id: 1, x: 0, y: 0, nearest: null, title: 'Mr. Blue Sky', artist: 'ELO', genre: 'Rock', tour: true }], 12345))
  page()
  const cat = screen.getByRole('region', { name: "What's in the catalog" })
  expect(await within(cat).findByText(/^Search 12,345 songs: English-language songs/)).toBeInTheDocument()
})

test('bring your own song: the five formats, the size limit, and the way there', () => {
  api()
  page()
  const up = screen.getByRole('region', { name: 'Bring your own song' })
  for (const f of ['MP3', 'M4A / AAC', 'OGG / Opus', 'FLAC', 'WAV']) expect(within(up).getByText(f)).toBeInTheDocument()
  expect(within(up).getByText(/25 MB/)).toBeInTheDocument()
  expect(within(up).getByRole('link', { name: 'Upload a song' })).toHaveAttribute('href', '/search')
})

test('plain limits', () => {
  api()
  page()
  const lim = screen.getByRole('region', { name: 'Plain limits' })
  expect(within(lim).getByText(/plays no audio/)).toBeInTheDocument()
  expect(within(lim).getByText(/English-language/)).toBeInTheDocument()
  expect(within(lim).getByText(/averages/)).toBeInTheDocument()
})

test('API down: headline, sentence and "Find a song" stay; the frame says so', async () => {
  api(FOUR_SONGS, TEN_MATCHES, 500)
  page()
  expect(await screen.findByText("The example isn't available right now.")).toBeInTheDocument()
  expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Find a song' })).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Example match' })).toBeNull()
})

test('empty catalog: says so plainly', async () => {
  api(mapOut([]))
  page()
  expect(await screen.findByText('No songs in the catalog yet.')).toBeInTheDocument()
})

test('fewer than ten matches: the staff shows what there is', async () => {
  api(FOUR_SONGS, BLUE_SKY_MATCHES)
  page()
  const staff = await screen.findByRole('group', { name: 'The 3 closest matches for Mr. Blue Sky' })
  expect(within(staff).getAllByRole('button')).toHaveLength(3)
})

test('no template labels: no "//" and no 01-style numbers', async () => {
  api()
  const { container } = page()
  await screen.findByRole('region', { name: 'Example match' })
  expect(container.textContent).not.toMatch(/\/\//)
  expect(container.textContent).not.toMatch(/\b0[1-9]\b/)
})

test('a failed refresh of data already shown keeps the example on screen (review #3)', async () => {
  // the matches were placed on a newer layout, so the page fetches the map again; that fails
  server.use(
    http.get('/api/map', ({ request }) =>
      new URL(request.url).searchParams.has('v') ? HttpResponse.json({ error: 'internal', message: 'boom' }, { status: 500 }) : HttpResponse.json(FOUR_SONGS),
    ),
    http.get('/api/recommendations', () => HttpResponse.json({ ...TEN_MATCHES, map_computed_at: '2026-12-18T09:00:00Z' })),
  )
  page()
  expect(await within(await screen.findByRole('region', { name: 'Example match' })).findByText('Golden Slumbers')).toBeInTheDocument()
  await new Promise((r) => setTimeout(r, 300)) // the catch-up request fails in this time
  expect(screen.queryByText("The example isn't available right now.")).toBeNull()
  expect(screen.getByRole('region', { name: 'Example match' })).toBeInTheDocument()
})

test('arrowing along the staff shows that match in the frame and stops the playhead (review #2)', async () => {
  playheadTiming.stepMs = 60000
  api()
  page()
  const staff = await screen.findByRole('group', { name: /ten closest matches/ })
  within(staff).getAllByRole('button')[0].focus()
  await userEvent.keyboard('{ArrowRight}{ArrowRight}')
  expect(within(frame()).getByText('Easy Lover')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Play' })).toBeInTheDocument()
})


test('one playhead: picking the 2nd note shows that pair in "Why a match matches" too (stage 7)', async () => {
  playheadTiming.stepMs = 60_000
  api()
  page()
  const why = screen.getByRole('region', { name: 'Why a match matches' })
  expect(await within(why).findByText(/Closest match: 45% overall/)).toBeInTheDocument()
  const staff = screen.getByRole('group', { name: /ten closest matches/ })
  await userEvent.click(within(staff).getAllByRole('button')[1])
  expect(within(frame()).getByText('Be Her')).toBeInTheDocument()
  expect(await within(why).findByText(/2nd closest: 44% overall/)).toBeInTheDocument()
  expect(within(why).getByText(/Mr\. Blue Sky and its 2nd closest match, Be Her/)).toBeInTheDocument()
})

test('why a match matches shows the pitch ring for the pair the playhead is on (stage 7)', async () => {
  playheadTiming.stepMs = 60_000
  api()
  page()
  const why = screen.getByRole('region', { name: 'Why a match matches' })
  expect(await within(why).findByRole('img', { name: /circle of fifths: Mr\. Blue Sky in .*, Golden Slumbers in / })).toBeInTheDocument()
  const staff = screen.getByRole('group', { name: /ten closest matches/ })
  await userEvent.click(within(staff).getAllByRole('button')[1])
  expect(await within(why).findByRole('img', { name: /circle of fifths: Mr\. Blue Sky in .*, Be Her in / })).toBeInTheDocument()
})


test('review #5: while the playhead plays, "Why a match matches" stays on the closest match', async () => {
  playheadTiming.stepMs = 40
  api()
  page()
  const why = screen.getByRole('region', { name: 'Why a match matches' })
  expect(await within(why).findByText(/Closest match: 45% overall/)).toBeInTheDocument()
  await new Promise((r) => setTimeout(r, 200))
  expect(within(frame()).queryByText('Golden Slumbers')).toBeNull() // the frame moved on
  expect(within(why).getByText(/Closest match: 45% overall/)).toBeInTheDocument()
})

test('review #1: the open comparison sheet keeps its pair while the playhead runs', async () => {
  playheadTiming.stepMs = 40
  api()
  page()
  const why = screen.getByRole('region', { name: 'Why a match matches' })
  await within(why).findByText(/Closest match: 45% overall/)
  await userEvent.click(within(why).getByRole('button', { name: 'Compare these two' }))
  const dialog = screen.getByRole('dialog')
  const before = dialog.textContent
  await new Promise((r) => setTimeout(r, 200))
  expect(screen.getByRole('dialog').textContent).toBe(before)
  expect(dialog).toHaveTextContent('Golden Slumbers')
})
