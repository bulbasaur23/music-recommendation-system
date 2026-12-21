import { act, renderHook, screen, waitFor } from '@testing-library/react'
import { delay, http, HttpResponse } from 'msw'
import { QueryClient } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Providers } from '@/Providers'
import { audioFile, sendFormDataLikeNode } from '@/test/files'
import { renderWithProviders } from '@/test/render'
import { server } from '@/test/server'
import { useAnalyzeUpload, useSearch } from './hooks'
import { useServerAwake, wakeTiming } from './serverAwake'

const READY = { status: 'ready', database: 'ok', services: 'loaded' }
const NOT_READY = { status: 'not_ready', database: 'ok', services: 'loading' }
const saved = { ...wakeTiming }
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

let ready = false
let searches = 0
beforeEach(() => {
  Object.assign(wakeTiming, { readyTimeoutMs: 40, wakePollMs: 20, wakeGiveUpMs: 400 })
  ready = false
  searches = 0
  server.use(http.get('/api/search', () => (searches++, HttpResponse.json({ catalog: [], itunes: [] }))))
})
afterEach(() => Object.assign(wakeTiming, saved))

/** /api/ready answers 503 until the test flips `ready`. */
const readyWhenFlipped = http.get('/api/ready', () => (ready ? HttpResponse.json(READY) : HttpResponse.json(NOT_READY, { status: 503 })))

function Probe() {
  const { state } = useServerAwake()
  const search = useSearch('blue sky')
  return <p>{`${state}:${search.fetchStatus}`}</p>
}

test('a warm server: checking, then awake, and the search goes out', async () => {
  server.use(http.get('/api/ready', () => HttpResponse.json(READY)))
  renderWithProviders(<Probe />)
  expect(screen.getByText(/^checking/)).toBeInTheDocument()
  await screen.findByText(/^awake/)
  await waitFor(() => expect(searches).toBe(1))
})

test('an API that never answers is "waking" and nothing else is sent', async () => {
  server.use(http.get('/api/ready', async () => (await delay('infinite'), HttpResponse.json(READY))))
  renderWithProviders(<Probe />)
  await screen.findByText(/^waking/)
  await sleep(150)
  expect(searches).toBe(0)
})

test('503 "not ready" is waking; once ready the search goes out', async () => {
  server.use(readyWhenFlipped)
  renderWithProviders(<Probe />)
  await screen.findByText(/^waking/)
  expect(searches).toBe(0)
  ready = true
  await screen.findByText(/^awake/)
  await waitFor(() => expect(searches).toBe(1))
})

test('after the give-up time it is "unreachable"', async () => {
  server.use(readyWhenFlipped)
  renderWithProviders(<Probe />)
  await screen.findByText(/^unreachable/, undefined, { timeout: 2000 })
})

test('an upload chosen while waking is sent only once the server is ready', async () => {
  await sendFormDataLikeNode()
  server.use(readyWhenFlipped)
  const uploads: boolean[] = []
  server.use(http.post('/api/analyze/upload', () => (uploads.push(ready), HttpResponse.json({ track_id: null, analysis_id: 'a1', song: null, stored: false }))))
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const wrapper = ({ children }: { children: ReactNode }) => <Providers client={client}>{children}</Providers>
  const { result } = renderHook(() => useAnalyzeUpload(), { wrapper })
  act(() => result.current.mutate(audioFile('song.mp3')))
  await sleep(120)
  expect(uploads).toEqual([])
  ready = true
  await waitFor(() => expect(uploads).toEqual([true]))
})
