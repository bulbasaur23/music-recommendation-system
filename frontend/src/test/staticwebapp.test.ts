import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

// Task 11 (Azure): the built site is served by Static Web Apps; this file is its routing.
const config = JSON.parse(readFileSync(resolve(__dirname, '../../public/staticwebapp.config.json'), 'utf8'))

test('page addresses fall back to index.html, files do not', () => {
  expect(config.navigationFallback.rewrite).toBe('/index.html')
  expect(config.navigationFallback.exclude).toContain('/assets/*')
})

test('every page (/, /search, the fallback) is checked again; hashed assets are cached for a year', () => {
  // Final review: a route rule for /index.html never matches a visit to / or /search
  expect(config.globalHeaders['Cache-Control']).toBe('no-cache')
  const headersFor = (route: string) => config.routes.find((r: { route: string }) => r.route === route)?.headers
  expect(headersFor('/assets/*')?.['Cache-Control']).toBe('public, max-age=31536000, immutable')
})
