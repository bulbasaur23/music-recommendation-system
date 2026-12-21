import { http, HttpResponse, type RequestHandler } from 'msw'

// Default answers for the mock API (filled in as routes are used)
export const handlers: RequestHandler[] = [
  // The server is awake unless a test says otherwise (Task 11: the site waits for /api/ready)
  http.get('/api/ready', () => HttpResponse.json({ status: 'ready', database: 'ok', services: 'loaded' })),
]
