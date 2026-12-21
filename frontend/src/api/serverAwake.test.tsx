import { act, fireEvent, renderHook, screen, waitFor } from '@testing-library/react'
import { delay, http, HttpResponse } from 'msw'
import { QueryClient } from '@tanstack/react-query'
import { type ReactNode, useState } from 'react'
import { Providers } from '@/Providers'
import { audioFile, sendFormDataLikeNode } from '@/test/files'
import { renderWithProviders } from '@/test/render'
import { server } from '@/test/server'
import { timing, useAnalyzeUpload, useMap, useSearch } from './hooks'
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

// ---- Final review: the server can fall asleep again (or be redeployed) after it was awake ----

const STARTING = () => HttpResponse.json({ error: 'starting', message: 'The server is starting up. Try again in a minute.' }, { status: 503 })
const ANALYSIS = { track_id: null, analysis_id: 'a1', song: null, stored: false }

function freshWrapper() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return ({ children }: { children: ReactNode }) => <Providers client={client}>{children}</Providers>
}

test('a search that finds the server asleep again: waking, then the search runs again once ready', async () => {
  ready = true
  let asleep = false
  server.use(
    readyWhenFlipped,
    http.get('/api/search', () => (searches++, asleep ? STARTING() : HttpResponse.json({ catalog: [], itunes: [] }))),
  )
  function Typing() {
    const { state } = useServerAwake()
    const [q, setQ] = useState('blue sky')
    const search = useSearch(q)
    return (
      <>
        <p>{`${state}:${search.status}`}</p>
        <button type="button" onClick={() => setQ('mr blue')}>
          type
        </button>
      </>
    )
  }
  renderWithProviders(<Typing />)
  await screen.findByText('awake:success')
  asleep = true
  ready = false
  fireEvent.click(screen.getByRole('button', { name: 'type' }))
  await screen.findByText(/^waking/)
  asleep = false
  ready = true
  await screen.findByText('awake:success')
  expect(searches).toBe(3) // the first, the one that found it asleep, the same one again
})

test('an upload that finds the server asleep again waits for it and is sent again', async () => {
  await sendFormDataLikeNode()
  ready = true
  let asleep = false
  const uploads: boolean[] = []
  server.use(readyWhenFlipped, http.post('/api/analyze/upload', () => (uploads.push(asleep), asleep ? STARTING() : HttpResponse.json(ANALYSIS))))
  const { result } = renderHook(() => ({ upload: useAnalyzeUpload(), state: useServerAwake().state }), { wrapper: freshWrapper() })
  await waitFor(() => expect(result.current.state).toBe('awake'))
  asleep = true
  ready = false
  act(() => result.current.upload.mutate(audioFile('song.mp3')))
  await waitFor(() => expect(result.current.state).toBe('waking'))
  asleep = false
  ready = true
  await waitFor(() => expect(result.current.upload.isSuccess).toBe(true))
  expect(uploads).toEqual([true, false])
})

test('"busy" (other analyses running) is not mistaken for sleep', async () => {
  await sendFormDataLikeNode()
  const savedBusy = timing.busyRetryMs
  timing.busyRetryMs = 5
  try {
    ready = true
    server.use(readyWhenFlipped, http.post('/api/analyze/upload', () => HttpResponse.json({ error: 'busy', message: 'Busy.' }, { status: 503 })))
    const { result } = renderHook(() => ({ upload: useAnalyzeUpload(), state: useServerAwake().state }), { wrapper: freshWrapper() })
    await waitFor(() => expect(result.current.state).toBe('awake'))
    act(() => result.current.upload.mutate(audioFile('song.mp3')))
    await waitFor(() => expect(result.current.upload.isError).toBe(true))
    expect(result.current.upload.error?.code).toBe('busy')
    expect(result.current.state).toBe('awake')
  } finally {
    timing.busyRetryMs = savedBusy
  }
})

test('after giving up, an analysis fails at once instead of waiting forever', async () => {
  await sendFormDataLikeNode()
  const uploads: string[] = []
  server.use(readyWhenFlipped, http.post('/api/analyze/upload', () => (uploads.push('x'), HttpResponse.json(ANALYSIS))))
  const { result } = renderHook(() => ({ upload: useAnalyzeUpload(), state: useServerAwake().state }), { wrapper: freshWrapper() })
  await waitFor(() => expect(result.current.state).toBe('unreachable'), { timeout: 2000 })
  act(() => result.current.upload.mutate(audioFile('song.mp3')))
  await waitFor(() => expect(result.current.upload.isError).toBe(true), { timeout: 300 })
  expect(uploads).toEqual([])
})

test('a failure on a server that is up does not flip the site to waking (no loop)', async () => {
  ready = true
  let maps = 0
  server.use(readyWhenFlipped, http.get('/api/map', () => (maps++, HttpResponse.error())))
  const seen: string[] = []
  function Watch() {
    const { state } = useServerAwake()
    seen.push(state)
    const map = useMap()
    return <p>{`${state}:${map.status}`}</p>
  }
  renderWithProviders(<Watch />)
  await screen.findByText('awake:error')
  await sleep(200)
  expect(maps).toBe(1)
  expect(seen.slice(seen.indexOf('awake'))).not.toContain('waking')
})
