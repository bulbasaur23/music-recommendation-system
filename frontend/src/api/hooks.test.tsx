import { QueryClient } from '@tanstack/react-query'
import { act, renderHook, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw/http'
import type { ReactNode } from 'react'
import { Providers } from '@/Providers'
import { BLUE_SKY_MATCHES, FOUR_SONGS, songOut } from '@/test/fixtures'
import { audioFile, sendFormDataLikeNode } from '@/test/files'
import { server } from '@/test/server'
import { ApiError } from './client'
import { useAnalyzeItunes, useAnalyzeUpload, useMap, useMapCatchUp, useRecommendations, useSearch } from './hooks'

function wrapper() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return ({ children }: { children: ReactNode }) => <Providers client={client}>{children}</Providers>
}

const urls: URL[] = []
beforeEach(() => {
  urls.length = 0
})

test('useSearch: nothing is sent for fewer than 2 characters', async () => {
  server.use(http.get('/api/search', ({ request }) => (urls.push(new URL(request.url)), HttpResponse.json({ catalog: [], itunes: [] }))))
  const { result } = renderHook(() => useSearch(' a '), { wrapper: wrapper() })
  await new Promise((r) => setTimeout(r, 30))
  expect(result.current.fetchStatus).toBe('idle')
  expect(urls).toHaveLength(0)
})

test('useSearch: asks /api/search with the trimmed text', async () => {
  server.use(
    http.get('/api/search', ({ request }) => {
      urls.push(new URL(request.url))
      return HttpResponse.json({ catalog: [songOut(1, 'Mr. Blue Sky', 'Electric Light Orchestra')], itunes: [] })
    }),
  )
  const { result } = renderHook(() => useSearch(' blue sky '), { wrapper: wrapper() })
  await waitFor(() => expect(result.current.isSuccess).toBe(true))
  expect(urls[0].searchParams.get('q')).toBe('blue sky')
  expect(result.current.data?.catalog[0].title).toBe('Mr. Blue Sky')
})

test('useSearch: "not found" is an ApiError with its code, and is not retried', async () => {
  let calls = 0
  server.use(http.get('/api/search', () => (calls++, HttpResponse.json({ error: 'not_found', message: "We couldn't find that song." }, { status: 404 }))))
  const client = new QueryClient() // default retries on: the hook itself must turn them off for 404
  const { result } = renderHook(() => useSearch('zzzz'), {
    wrapper: ({ children }) => <Providers client={client}>{children}</Providers>,
  })
  await waitFor(() => expect(result.current.isError).toBe(true))
  expect(result.current.error).toBeInstanceOf(ApiError)
  expect((result.current.error as ApiError).code).toBe('not_found')
  expect(calls).toBe(1)
})

test('useAnalyzeItunes posts to /api/analyze/itunes/{id}', async () => {
  server.use(
    http.post('/api/analyze/itunes/:id', ({ params }) =>
      HttpResponse.json({ track_id: 7, analysis_id: null, song: songOut(7, 'New', 'Someone'), stored: true, seen: params.id }),
    ),
  )
  const { result } = renderHook(() => useAnalyzeItunes(), { wrapper: wrapper() })
  let answer: unknown
  await act(async () => {
    answer = await result.current.mutateAsync(1234)
  })
  expect(answer).toMatchObject({ track_id: 7, seen: '1234' })
})

test('useRecommendations: by analysis_id, and by track_id with groups', async () => {
  server.use(http.get('/api/recommendations', ({ request }) => (urls.push(new URL(request.url)), HttpResponse.json(BLUE_SKY_MATCHES))))
  const a = renderHook(() => useRecommendations({ analysisId: 'abc' }), { wrapper: wrapper() })
  await waitFor(() => expect(a.result.current.isSuccess).toBe(true))
  expect(urls[0].searchParams.get('analysis_id')).toBe('abc')
  expect(urls[0].searchParams.has('track_id')).toBe(false)
  const b = renderHook(() => useRecommendations({ trackId: 1 }, { groups: ['rhythm', 'genre'] }), { wrapper: wrapper() })
  await waitFor(() => expect(b.result.current.isSuccess).toBe(true))
  expect(urls[1].searchParams.get('track_id')).toBe('1')
  expect(urls[1].searchParams.get('groups')).toBe('rhythm,genre')
})

test('useRecommendations: changing the parts keeps the old list while the new one loads', async () => {
  let release: (() => void) | undefined
  server.use(
    http.get('/api/recommendations', async ({ request }) => {
      if (new URL(request.url).searchParams.get('groups')) await new Promise<void>((r) => (release = r))
      return HttpResponse.json(BLUE_SKY_MATCHES)
    }),
  )
  const { result, rerender } = renderHook(({ groups }: { groups?: string[] }) => useRecommendations({ trackId: 1 }, { groups }), {
    wrapper: wrapper(),
    initialProps: {},
  })
  await waitFor(() => expect(result.current.isSuccess).toBe(true))
  rerender({ groups: ['rhythm'] })
  expect(result.current.data?.results).toHaveLength(3) // still the previous answer
  expect(result.current.isPlaceholderData).toBe(true)
  await waitFor(() => expect(release).toBeDefined()) // the new request is in flight
  act(() => release!())
  await waitFor(() => expect(result.current.isPlaceholderData).toBe(false))
})

test('useRecommendations: a different song does not show the previous song\'s list meanwhile', async () => {
  let hold: (() => void) | undefined
  server.use(
    http.get('/api/recommendations', async ({ request }) => {
      if (new URL(request.url).searchParams.get('track_id') === '2') await new Promise<void>((r) => (hold = r))
      return HttpResponse.json(BLUE_SKY_MATCHES)
    }),
  )
  const { result, rerender } = renderHook(({ id }: { id: number }) => useRecommendations({ trackId: id }), { wrapper: wrapper(), initialProps: { id: 1 } })
  await waitFor(() => expect(result.current.isSuccess).toBe(true))
  rerender({ id: 2 })
  expect(result.current.data).toBeUndefined()
  await waitFor(() => expect(hold).toBeDefined())
  act(() => hold!())
})

test('useMapCatchUp: a recommendation laid out after the map in hand fetches the map again past the browser cache (review item 8)', async () => {
  const later = { ...FOUR_SONGS, computed_at: '2026-12-18T08:00:00Z' }
  server.use(
    http.get('/api/map', ({ request }) => {
      const url = new URL(request.url)
      urls.push(url)
      return HttpResponse.json(url.searchParams.get('v') ? later : FOUR_SONGS)
    }),
  )
  const { result, rerender } = renderHook(({ layout }: { layout?: string | null }) => {
    const map = useMap()
    useMapCatchUp(layout)
    return map
  }, { wrapper: wrapper(), initialProps: { layout: undefined as string | null | undefined } })
  await waitFor(() => expect(result.current.data?.computed_at).toBe('2026-12-17T08:00:00Z'))
  rerender({ layout: '2026-12-17T08:00:00Z' }) // the same layout: nothing to do
  rerender({ layout: null })
  await act(() => new Promise((r) => setTimeout(r, 30)))
  expect(urls).toHaveLength(1)
  rerender({ layout: '2026-12-18T08:00:00Z' })
  await waitFor(() => expect(result.current.data?.computed_at).toBe('2026-12-18T08:00:00Z'))
  expect(urls).toHaveLength(2)
  expect(urls[1].searchParams.get('v')).toBe('2026-12-18T08:00:00Z')
})

test('useAnalyzeUpload posts the file as multipart field "file"', async () => {
  await sendFormDataLikeNode()
  let body = ''
  server.use(
    http.post('/api/analyze/upload', async ({ request }) => {
      body = await request.text()
      return HttpResponse.json({ track_id: null, analysis_id: 'a1', song: null, stored: false })
    }),
  )
  const { result } = renderHook(() => useAnalyzeUpload(), { wrapper: wrapper() })
  let answer: unknown
  await act(async () => {
    answer = await result.current.mutateAsync(audioFile('my song.mp3'))
  })
  expect(answer).toMatchObject({ analysis_id: 'a1', stored: false })
  expect(body).toContain('name="file"; filename="my song.mp3"')
})

test('useAnalyzeUpload: a 413 too_large answer is an ApiError with that code', async () => {
  await sendFormDataLikeNode()
  server.use(http.post('/api/analyze/upload', () => HttpResponse.json({ error: 'too_large', message: 'That file is too big.' }, { status: 413 })))
  const { result } = renderHook(() => useAnalyzeUpload(), { wrapper: wrapper() })
  await act(async () => {
    await result.current.mutateAsync(audioFile('a.wav')).catch(() => {})
  })
  await waitFor(() => expect(result.current.error).toBeInstanceOf(ApiError))
  expect(result.current.error?.code).toBe('too_large')
})
