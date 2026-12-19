import { fireEvent, screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw/http'
import type { SongOut } from '@/api/types'
import { FOUR_SONGS, profileOut, songOut } from '@/test/fixtures'
import { renderWithProviders } from '@/test/render'
import { server } from '@/test/server'
import { AnalysisSheet, type SheetPair } from './AnalysisSheet'
import { tabStops } from './tabStops'

const you: SongOut = { ...songOut(1, 'Mr. Blue Sky', 'Electric Light Orchestra', [0.2, 0.3]), track_view_url: 'https://music.apple.com/song/1' }
const match: SongOut = songOut(2, 'Golden Slumbers', 'The Beatles', [0.6, 0.5])
const PAIR: SheetPair = {
  you,
  youProfile: profileOut(),
  match,
  matchProfile: profileOut({ tempo: 124 }),
  score: 0.449,
  breakdown: { timbre: 0.143, rhythm: 0.584, harmony: 0.419, dynamics: 0.854, genre: 0.295, clap: 0.396 },
  rank: 0,
}

function setup(pair: SheetPair = PAIR, onClose = vi.fn()) {
  server.use(http.get('/api/map', () => HttpResponse.json(FOUR_SONGS)))
  const view = renderWithProviders(
    <>
      <button type="button">Behind</button>
      <AnalysisSheet pair={pair} onClose={onClose} />
    </>,
  )
  return { onClose, view }
}

test('a focused dialog: the page behind is inert, focus starts on the close button', () => {
  setup()
  const dialog = screen.getByRole('dialog', { name: 'Mr. Blue Sky and Golden Slumbers' })
  expect(dialog).toHaveAttribute('aria-modal', 'true')
  expect(document.querySelector('[inert]')).toContainElement(screen.getByText('Behind'))
  expect(within(dialog).getByRole('button', { name: 'Close' })).toHaveFocus()
  expect(document.body.style.overflow).toBe('hidden')
})

test('Esc and the close button call onClose; the page is reachable again after unmount', () => {
  const { onClose, view } = setup()
  fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' })
  fireEvent.click(screen.getByRole('button', { name: 'Close' }))
  expect(onClose).toHaveBeenCalledTimes(2)
  view.unmount()
  expect(document.querySelector('[inert]')).toBeNull()
  expect(document.body.style.overflow).toBe('')
})

test('Tab stays inside the sheet', () => {
  setup()
  const dialog = screen.getByRole('dialog')
  const close = within(dialog).getByRole('button', { name: 'Close' })
  fireEvent.keyDown(dialog, { key: 'Tab', shiftKey: true })
  expect(dialog).toContainElement(document.activeElement as HTMLElement)
  expect(close).not.toHaveFocus() // wrapped to the last focusable element
})

test('tabs: Comparison first; arrow keys move between the five tabs', () => {
  setup()
  const tabs = within(screen.getByRole('tablist', { name: 'Views' })).getAllByRole('tab')
  expect(tabs.map((t) => t.textContent)).toEqual(['Comparison', 'Pitch profile', 'Six parts', 'Map', 'Facts'])
  expect(tabs[0]).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByRole('tabpanel', { name: 'Comparison' })).toContainElement(screen.getByText('118 vs 124 BPM'))
  fireEvent.keyDown(tabs[0], { key: 'ArrowRight' })
  expect(tabs[1]).toHaveAttribute('aria-selected', 'true')
  expect(tabs[1]).toHaveFocus()
  expect(screen.getByRole('tabpanel', { name: 'Pitch profile' })).toBeInTheDocument()
  fireEvent.keyDown(tabs[1], { key: 'End' })
  expect(screen.getByRole('tabpanel', { name: 'Facts' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('tab', { name: 'Six parts' }))
  expect(screen.getByRole('list', { name: 'Similarity in each part' })).toBeInTheDocument()
})

test('header: both songs, the rank, the overall score and their Apple Music links', () => {
  setup()
  const dialog = screen.getByRole('dialog')
  expect(within(dialog).getByText('Closest match')).toBeInTheDocument()
  expect(within(dialog).getByText('45%')).toBeInTheDocument()
  expect(within(dialog).getByRole('link', { name: 'Open Mr. Blue Sky in Apple Music' })).toHaveAttribute('href', 'https://music.apple.com/song/1')
  expect(within(dialog).getByText('No Apple Music link')).toBeInTheDocument() // the match has none
})

test('map tab without a map point says the song is not on the map yet', async () => {
  setup({ ...PAIR, you: { ...you, map: null } })
  fireEvent.click(screen.getByRole('tab', { name: 'Map' }))
  expect(await screen.findByText("Mr. Blue Sky isn't on the map yet.")).toBeInTheDocument()
})

test('map tab with both points draws the map', async () => {
  setup()
  fireEvent.click(screen.getByRole('tab', { name: 'Map' }))
  expect(await screen.findByRole('img', { name: 'Song map: Mr. Blue Sky and Golden Slumbers' })).toBeInTheDocument()
})

test('Esc still closes after a click on a part of the sheet that takes no focus', () => {
  const { onClose } = setup()
  ;(document.activeElement as HTMLElement).blur() // e.g. a click on the title: focus falls to <body>
  expect(document.activeElement).toBe(document.body)
  fireEvent.keyDown(document.body, { key: 'Escape' })
  expect(onClose).toHaveBeenCalledTimes(1)
})

test('the Tab trap counts only what Tab can reach: unselected tab buttons are left out (review item 11)', () => {
  setup()
  const stops = tabStops(screen.getByRole('dialog'))
  expect(stops.length).toBeGreaterThan(0)
  expect(stops.filter((el) => el.getAttribute('tabindex') === '-1')).toEqual([])
  expect(stops).toContain(screen.getByRole('tab', { name: 'Comparison' }))
  expect(stops).not.toContain(screen.getByRole('tab', { name: 'Facts' }))
})
