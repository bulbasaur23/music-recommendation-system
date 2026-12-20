import { act, screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw/http'
import { FOUR_SONGS, TEN_MATCHES } from '@/test/fixtures'
import { renderWithProviders } from '@/test/render'
import { server } from '@/test/server'
import { observed } from '@/test/setup'
import HomePage from './HomePage'

function api(status = 200) {
  server.use(
    http.get('/api/map', () => HttpResponse.json(FOUR_SONGS, { status })),
    http.get('/api/recommendations', () => HttpResponse.json(TEN_MATCHES, { status })),
  )
}
const how = () => screen.getByRole('region', { name: 'How it works' })
const stages = () => within(how()).getAllByRole('listitem').filter((li) => li.parentElement?.classList.contains('pipeline'))

test('five stages, in order', async () => {
  api()
  renderWithProviders(<HomePage />)
  expect(within(how()).getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual([
    'A 30-second preview',
    'Measured in 30-second windows',
    'Six groups, 652 numbers',
    'Compared by cosine similarity',
    'Ten closest',
  ])
  expect(how().querySelector('ol.pipeline')).toBeInTheDocument()
})

test('real values: the example song, its tempo, the six group sizes, the closest match’s parts, the first three matches', async () => {
  api()
  renderWithProviders(<HomePage />)
  const [preview, windows, groups, compared, closest] = stages()
  expect(await within(preview).findByText('Mr. Blue Sky, Electric Light Orchestra')).toBeInTheDocument()
  expect(within(windows).getByText('118 BPM, faster than 61% of the catalog')).toBeInTheDocument()
  const sizes = within(groups).getAllByRole('listitem').map((li) => li.textContent)
  expect(sizes).toEqual(['Timbre 55', 'Rhythm 21', 'Harmony 38', 'Dynamics 8', 'Genre 18', 'Overall sound 512'])
  expect(within(compared).getByText(/Golden Slumbers/)).toBeInTheDocument()
  expect(within(compared).getByRole('list', { name: 'Similarity in each part' })).toBeInTheDocument()
  expect(within(closest).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
    'Closest match: Golden Slumbers (45%)',
    '2nd closest: Be Her (44%)',
    '3rd closest: Easy Lover (41%)',
  ])
})

test('the six group sizes add up to 652', async () => {
  api()
  renderWithProviders(<HomePage />)
  const [, , groups] = stages()
  const total = within(groups).getAllByRole('listitem').reduce((n, li) => n + Number(li.textContent!.match(/\d+$/)![0]), 0)
  expect(total).toBe(652)
})

test('API down: the stages still read as text, without the values', async () => {
  api(500)
  renderWithProviders(<HomePage />)
  expect(await screen.findByText("The example isn't available right now.")).toBeInTheDocument()
  expect(stages()).toHaveLength(5)
  expect(within(how()).queryByText(/Mr\. Blue Sky/)).toBeNull()
  expect(within(stages()[2]).getAllByRole('listitem')).toHaveLength(6) // the sizes are facts about Segue, not the example
})

test('the pipeline is marked seen when it scrolls into view', async () => {
  api()
  renderWithProviders(<HomePage />)
  const pipeline = how().querySelector('ol.pipeline')!
  expect(pipeline).toHaveAttribute('data-seen', 'false')
  const mine = observed.find((o) => o.el === pipeline)!
  act(() => mine.cb([{ isIntersecting: true, target: pipeline } as unknown as IntersectionObserverEntry], {} as IntersectionObserver))
  expect(pipeline).toHaveAttribute('data-seen', 'true')
})
