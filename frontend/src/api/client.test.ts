import { http, HttpResponse } from 'msw/http'
import { server } from '@/test/server'
import { ApiError, apiGet, apiPost } from './client'

test('API errors keep their code and message', async () => {
  server.use(
    http.get('/api/map', () =>
      HttpResponse.json(
        { error: 'starting', message: 'The server is starting up. Try again in a minute.' },
        { status: 503 },
      ),
    ),
  )
  const error = await apiGet('/api/map').catch((e: unknown) => e)
  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({
    status: 503,
    code: 'starting',
    message: 'The server is starting up. Try again in a minute.',
  })
})

test('non-JSON errors become network ApiErrors', async () => {
  server.use(http.get('/api/map', () => new HttpResponse('<html>Bad gateway</html>', { status: 502 })))
  await expect(apiGet('/api/map')).rejects.toMatchObject({ status: 502, code: 'network' })
})

test('a rejected fetch becomes a network ApiError', async () => {
  server.use(http.get('/api/map', () => HttpResponse.error()))
  await expect(apiGet('/api/map')).rejects.toMatchObject({ status: 0, code: 'network' })
})

test('a 200 that is not JSON is a network ApiError, not a crash', async () => {
  server.use(http.get('/api/map', () => new HttpResponse('<html>captive portal</html>', { status: 200 })))
  await expect(apiGet('/api/map')).rejects.toMatchObject({ code: 'network' })
})

test('query params are encoded, booleans as true/false', async () => {
  let seen = ''
  server.use(
    http.get('/api/recommendations', ({ request }) => {
      seen = new URL(request.url).search
      return HttpResponse.json({ results: [], groups: [] })
    }),
  )
  await apiGet('/api/recommendations', { track_id: 7, groups: 'timbre,clap', touch: false, q: 'a&b' })
  expect(seen).toBe('?track_id=7&groups=timbre%2Cclap&touch=false&q=a%26b')
})

test('apiPost sends the form as a POST and returns the JSON', async () => {
  // jsdom's FormData can't go through Node's fetch, so check what the client hands to fetch
  const fetchSpy = vi
    .spyOn(globalThis, 'fetch')
    .mockResolvedValue(new Response(JSON.stringify({ ok: 1 }), { status: 200 }))
  const form = new FormData()
  form.append('file', new File(['x'], 'song.mp3'))
  await expect(apiPost('/api/analyze/upload', form)).resolves.toEqual({ ok: 1 })
  expect(fetchSpy).toHaveBeenCalledWith('/api/analyze/upload', { method: 'POST', body: form })
  fetchSpy.mockRestore()
})

describe('VITE_API_BASE (Task 11: the site and the API live at different addresses)', () => {
  afterEach(() => vi.unstubAllEnvs())

  test('prefixes every GET, a trailing slash ignored', async () => {
    vi.stubEnv('VITE_API_BASE', 'https://api.example.test/')
    const seen: string[] = []
    server.use(http.get('https://api.example.test/api/search', ({ request }) => (seen.push(request.url), HttpResponse.json({ ok: true }))))
    await apiGet('/api/search', { q: 'x' })
    expect(seen).toEqual(['https://api.example.test/api/search?q=x'])
  })

  test('prefixes POSTs too', async () => {
    vi.stubEnv('VITE_API_BASE', 'https://api.example.test')
    const seen: string[] = []
    server.use(http.post('https://api.example.test/api/analyze/itunes/7', ({ request }) => (seen.push(request.url), HttpResponse.json({ ok: true }))))
    await apiPost('/api/analyze/itunes/7')
    expect(seen).toEqual(['https://api.example.test/api/analyze/itunes/7'])
  })

  test('empty means the same origin as the page', async () => {
    vi.stubEnv('VITE_API_BASE', '')
    const seen: string[] = []
    server.use(http.get('/api/search', ({ request }) => (seen.push(new URL(request.url).pathname), HttpResponse.json({ ok: true }))))
    await apiGet('/api/search', { q: 'x' })
    expect(seen).toEqual(['/api/search'])
  })
})
