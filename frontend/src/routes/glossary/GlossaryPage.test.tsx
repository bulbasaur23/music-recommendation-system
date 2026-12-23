import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw/http'
import { vi } from 'vitest'
import App from '@/App'
import { PART_NAMES, PARTS } from '@/routes/search/parts'
import { profileOut, recommendationsOut, songOut } from '@/test/fixtures'
import { renderWithProviders } from '@/test/render'
import { server } from '@/test/server'
import { GLOSSARY } from './entries'

const entries = GLOSSARY.flatMap((g) => g.entries)

test('every part and every measured trait the site shows is explained', () => {
  const terms = entries.map((e) => e.term)
  for (const part of PARTS) expect(terms).toContain(PART_NAMES[part])
  for (const trait of profileOut().traits) expect(terms).toContain(trait.label)
  for (const other of ['Key', 'Pitch profile', 'Match %', 'Song map']) expect(terms).toContain(other)
})

test('each entry has its own address, and says it simply, then exactly, then where it shows', () => {
  expect(new Set(entries.map((e) => e.id)).size).toBe(entries.length)
  renderWithProviders(<App />, { route: '/glossary' })
  expect(screen.getByRole('heading', { level: 1, name: 'Glossary' })).toBeInTheDocument()
  for (const e of entries) {
    const article = document.getElementById(e.id)!
    expect(within(article).getByRole('heading', { level: 3 })).toHaveTextContent(e.term)
    for (const text of [e.simple, e.exact, e.where]) expect(article).toHaveTextContent(text)
  }
})

test('it reads fully while the API is asleep', () => {
  server.use(http.get('/api/ready', () => HttpResponse.json({ error: 'starting', message: '' }, { status: 503 })))
  renderWithProviders(<App />, { route: '/glossary' })
  expect(document.getElementById('timbre')).toHaveTextContent('colour of a sound')
})

test('a link to one word scrolls to it', async () => {
  const into = vi.fn()
  Element.prototype.scrollIntoView = into
  renderWithProviders(<App />, { route: '/glossary#key-clarity' })
  await waitFor(() => expect(into.mock.contexts[0]).toBe(document.getElementById('key-clarity')))
})

test('the footer and the home page link here', () => {
  renderWithProviders(<App />, { route: '/' })
  expect(within(screen.getByRole('contentinfo')).getByRole('link', { name: 'Glossary' })).toHaveAttribute('href', '/glossary')
  expect(screen.getByRole('link', { name: 'More words, explained in the glossary' })).toHaveAttribute('href', '/glossary')
})

test('from the search page and the open sheet it opens in a new tab: an upload’s results live only on that page', async () => {
  server.use(
    http.get('/api/recommendations', () =>
      HttpResponse.json({
        ...recommendationsOut([{ song: songOut(2, 'Song 2', 'Artist 2', [0.3, 0.4]), score: 0.6, parts: [0.3, 0.5, 0.4, 0.8, 0.2, 0.4] }]),
        query: songOut(1, 'Mr. Blue Sky', 'Electric Light Orchestra', [0.2, 0.3]),
        query_profile: profileOut(),
      }),
    ),
  )
  renderWithProviders(<App />, { route: '/search?song=1' })
  const link = screen.getByRole('link', { name: 'What do these words mean? (opens in a new tab)' })
  expect(link).toHaveAttribute('href', '/glossary')
  expect(link).toHaveAttribute('target', '_blank')
  fireEvent.click(within(await screen.findByRole('list', { name: 'Matches, closest first' })).getAllByRole('button')[0])
  const inSheet = within(await screen.findByRole('dialog')).getByRole('link', { name: 'What do these words mean? (opens in a new tab)' })
  expect(inSheet).toHaveAttribute('target', '_blank')
})
