/** Accessibility (Task 10 stage 5): axe on every page and on each tab of the open sheet.
 *  Colour contrast is off here (jsdom can't lay out or paint); palettes.test.ts gates it. */
import { act, fireEvent, screen, within } from '@testing-library/react'
import axe from 'axe-core'
import { http, HttpResponse } from 'msw/http'
import App from '@/App'
import { FOUR_SONGS, profileOut, recommendationsOut, songOut } from '@/test/fixtures'
import { renderWithProviders } from '@/test/render'
import { server } from '@/test/server'
import { observed } from '@/test/setup'

const BLUE = { ...songOut(1, 'Mr. Blue Sky', 'Electric Light Orchestra', [0.2, 0.3]), track_view_url: 'https://music.apple.com/song/1' }
const RECS = {
  ...recommendationsOut(
    Array.from({ length: 10 }, (_, i) => ({ song: songOut(i + 2, `Song ${i + 2}`, `Artist ${i + 2}`, [0.3 + i / 50, 0.4]), score: 0.6 - i * 0.02, parts: [0.3, 0.5, 0.4, 0.8, 0.2, 0.4] })),
  ),
  query: BLUE,
  query_profile: profileOut(),
}

beforeEach(() => {
  server.use(
    http.get('/api/map', () => HttpResponse.json(FOUR_SONGS)),
    http.get('/api/recommendations', () => HttpResponse.json(RECS)),
    http.get('/api/ready', () => HttpResponse.json({ status: 'ready', database: 'ok', services: 'loaded' })),
  )
})

async function violations(root: Element = document.body) {
  const result = await axe.run(root, { rules: { 'color-contrast': { enabled: false } } })
  return result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)
}

test.each(['/', '/search', '/settings', '/glossary', '/no-such-page'])('%s has no axe violations', async (route) => {
  renderWithProviders(<App />, { route })
  await screen.findAllByRole('heading', { level: 1 })
  expect(await violations()).toEqual([])
})

test('the search page with ten matches has no axe violations', async () => {
  renderWithProviders(<App />, { route: '/search?song=1' })
  await screen.findByRole('list', { name: 'Matches, closest first' })
  expect(await violations()).toEqual([])
})

test('every tab of the open comparison sheet has no axe violations', async () => {
  renderWithProviders(<App />, { route: '/search?song=1' })
  const list = await screen.findByRole('list', { name: 'Matches, closest first' })
  fireEvent.click(within(list).getAllByRole('button')[0])
  const dialog = await screen.findByRole('dialog')
  for (const tab of within(dialog).getAllByRole('tab')) {
    fireEvent.click(tab)
    expect(await violations(dialog), tab.textContent ?? '').toEqual([])
  }
})

test('the open Upload menu has no axe violations', async () => {
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.click(await screen.findByRole('button', { name: 'Choose a format' }))
  await screen.findByRole('menu')
  expect(await violations()).toEqual([])
})

test('the home page with its example loaded, playhead paused, has no axe violations (stage 6)', async () => {
  renderWithProviders(<App />, { route: '/' })
  await screen.findByRole('region', { name: 'Example match' })
  fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
  await screen.findByRole('button', { name: 'Play' })
  await screen.findByRole('img', { name: /Song map: Mr\. Blue Sky/ })
  expect(await violations()).toEqual([])
})

test('the home page with the pipeline seen and the pitch ring drawn has no axe violations (stage 7)', async () => {
  renderWithProviders(<App />, { route: '/' })
  await screen.findByRole('img', { name: /circle of fifths/ })
  const pipeline = document.querySelector('ol.pipeline')!
  const mine = observed.find((o) => o.el === pipeline)!
  act(() => mine.cb([{ isIntersecting: true, target: pipeline } as unknown as IntersectionObserverEntry], {} as IntersectionObserver))
  expect(pipeline).toHaveAttribute('data-seen', 'true')
  fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
  expect(await violations()).toEqual([])
})

test('the search page with a song waiting for "Analyse this song" and the presets has no axe violations (stage 7)', async () => {
  server.use(http.get('/api/search', () => HttpResponse.json({ catalog: [], itunes: [{ ...BLUE, track_id: null, itunes_track_id: 777 }] })))
  renderWithProviders(<App />, { route: '/search' })
  fireEvent.change(screen.getByRole('combobox', { name: 'Song title or artist' }), { target: { value: 'blue sky' } })
  fireEvent.click(await screen.findByRole('option', { name: /Mr\. Blue Sky/ }))
  await screen.findByRole('button', { name: 'Analyse this song (about 10 s)' })
  expect(screen.getByRole('radiogroup', { name: 'Presets' })).toBeInTheDocument()
  expect(await violations()).toEqual([])
})
