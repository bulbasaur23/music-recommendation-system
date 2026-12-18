import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw/http'
import type { SongOut } from '@/api/types'
import { songOut } from '@/test/fixtures'
import { server } from '@/test/server'
import { PreviewButton, PreviewPlayer } from './PreviewPlayer'

const song = (id: number, preview: string | null): SongOut => ({ ...songOut(id, `Song ${id}`, 'Someone'), preview_url: preview })
let played: string[]
let paused: number

beforeEach(() => {
  played = []
  paused = 0
  vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(function (this: HTMLMediaElement) {
    played.push(this.src)
    return this.src.includes('dead') ? Promise.reject(new DOMException('gone', 'NotSupportedError')) : Promise.resolve()
  })
  vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {
    paused++
  })
})
afterEach(() => vi.restoreAllMocks())

function setup(...songs: SongOut[]) {
  render(
    <PreviewPlayer>
      {songs.map((s) => (
        <div key={s.itunes_track_id} data-testid={`row-${s.track_id}`}>
          <PreviewButton song={s} />
        </div>
      ))}
    </PreviewPlayer>,
  )
}
const button = (id: number) => screen.getByTestId(`row-${id}`).querySelector('button')!

test('one at a time: playing B pauses A', async () => {
  setup(song(1, 'https://audio.example/a.m4a'), song(2, 'https://audio.example/b.m4a'))
  await act(async () => fireEvent.click(button(1)))
  expect(button(1)).toHaveTextContent('Pause preview')
  expect(button(1)).toHaveAttribute('aria-pressed', 'true')
  await act(async () => fireEvent.click(button(2)))
  expect(played).toEqual(['https://audio.example/a.m4a', 'https://audio.example/b.m4a'])
  expect(paused).toBeGreaterThan(0)
  expect(button(1)).toHaveTextContent('Play preview')
  expect(button(2)).toHaveTextContent('Pause preview')
  await act(async () => fireEvent.click(button(2)))
  expect(button(2)).toHaveTextContent('Play preview')
})

test('a dead link asks the server for a fresh one once, then plays it', async () => {
  const refreshes: string[] = []
  server.use(
    http.post('/api/tracks/:id/preview', ({ params }) => {
      refreshes.push(String(params.id))
      return HttpResponse.json({ preview_url: 'https://audio.example/fresh.m4a' })
    }),
  )
  setup(song(3, 'https://audio.example/dead.m4a'))
  await act(async () => fireEvent.click(button(3)))
  await waitFor(() => expect(played).toEqual(['https://audio.example/dead.m4a', 'https://audio.example/fresh.m4a']))
  expect(refreshes).toEqual(['3'])
  expect(button(3)).toHaveTextContent('Pause preview')
})

test('no fresh link either: the button says so and stays disabled', async () => {
  server.use(http.post('/api/tracks/:id/preview', () => HttpResponse.json({ preview_url: null })))
  setup(song(4, 'https://audio.example/dead.m4a'))
  await act(async () => fireEvent.click(button(4)))
  await waitFor(() => expect(button(4)).toHaveTextContent('No preview'))
  expect(button(4)).toBeDisabled()
})

test('a song without a preview has a disabled button', () => {
  setup(song(5, null))
  expect(button(5)).toHaveTextContent('No preview')
  expect(button(5)).toBeDisabled()
})
