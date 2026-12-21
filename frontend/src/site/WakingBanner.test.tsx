import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, http, HttpResponse } from 'msw'
import { wakeTiming } from '@/api/serverAwake'
import { renderWithProviders } from '@/test/render'
import { server } from '@/test/server'
import { WakingBanner } from './WakingBanner'

const saved = { ...wakeTiming }
beforeEach(() => Object.assign(wakeTiming, { readyTimeoutMs: 40, wakePollMs: 20, wakeGiveUpMs: 300 }))
afterEach(() => Object.assign(wakeTiming, saved))

const WAKING = 'Waking up the server. After a quiet spell this takes about 1–3 minutes.'
const GAVE_UP = "The server didn't wake up. Try again in a few minutes."

test('nothing shows while the server answers ready', async () => {
  server.use(http.get('/api/ready', () => HttpResponse.json({ status: 'ready', database: 'ok', services: 'loaded' })))
  renderWithProviders(<WakingBanner />)
  await new Promise((r) => setTimeout(r, 100))
  // The live region stays on the page (so a later message is announced), but empty
  expect(screen.getByRole('status')).toBeEmptyDOMElement()
})

test('a sleeping server shows the waking note, then the give-up note, and "Try again" starts over', async () => {
  server.use(http.get('/api/ready', async () => (await delay('infinite'), HttpResponse.json({}))))
  renderWithProviders(<WakingBanner />)
  expect(await screen.findByText(WAKING)).toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent(WAKING)
  expect(await screen.findByText(GAVE_UP, undefined, { timeout: 2000 })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText(WAKING)).toBeInTheDocument()
})
