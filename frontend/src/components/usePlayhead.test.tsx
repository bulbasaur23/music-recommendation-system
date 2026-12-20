import { act, renderHook } from '@testing-library/react'
import { setMatchMedia } from '@/test/setup'
import { REDUCED_MOTION } from '@/site/useMediaQuery'
import { usePlayhead } from './usePlayhead'

beforeEach(() => vi.useFakeTimers())
afterEach(() => {
  vi.useRealTimers()
  setMatchMedia({})
})

const tick = (ms: number) => act(() => { vi.advanceTimersByTime(ms) })

test('steps every 2.5 s and wraps after the last match', () => {
  const { result } = renderHook(() => usePlayhead(3))
  expect(result.current).toMatchObject({ index: 0, playing: true })
  tick(2500)
  expect(result.current.index).toBe(1)
  tick(2500)
  expect(result.current.index).toBe(2)
  tick(2500)
  expect(result.current.index).toBe(0)
})

test('under reduced motion it starts paused on the closest match and never moves', () => {
  setMatchMedia({ [REDUCED_MOTION]: true })
  const { result } = renderHook(() => usePlayhead(5))
  expect(result.current).toMatchObject({ index: 0, playing: false })
  tick(10000)
  expect(result.current.index).toBe(0)
})

test('select pauses and jumps to that match', () => {
  const { result } = renderHook(() => usePlayhead(10))
  act(() => result.current.select(4))
  expect(result.current).toMatchObject({ index: 4, playing: false })
  tick(10000)
  expect(result.current.index).toBe(4)
})

test('pause and play', () => {
  const { result } = renderHook(() => usePlayhead(10))
  act(() => result.current.pause())
  tick(5000)
  expect(result.current).toMatchObject({ index: 0, playing: false })
  act(() => result.current.play())
  tick(2500)
  expect(result.current).toMatchObject({ index: 1, playing: true })
})

test('pauses while the tab is hidden', () => {
  const { result } = renderHook(() => usePlayhead(10))
  const hidden = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
  act(() => { document.dispatchEvent(new Event('visibilitychange')) })
  tick(10000)
  expect(result.current.index).toBe(0)
  hidden.mockReturnValue('visible')
  act(() => { document.dispatchEvent(new Event('visibilitychange')) })
  tick(2500)
  expect(result.current.index).toBe(1)
  hidden.mockRestore()
})

test('no matches: index 0, never ticks', () => {
  const { result } = renderHook(() => usePlayhead(0))
  tick(10000)
  expect(result.current.index).toBe(0)
})

test('a new set of matches starts again at the closest', () => {
  const { result, rerender } = renderHook(({ n }) => usePlayhead(n), { initialProps: { n: 10 } })
  tick(5000)
  expect(result.current.index).toBe(2)
  rerender({ n: 6 })
  expect(result.current.index).toBe(0)
})

test('turning reduced motion on while the page is open pauses it (review #15)', () => {
  const { result, rerender } = renderHook(() => usePlayhead(10))
  tick(2500)
  expect(result.current.index).toBe(1)
  setMatchMedia({ [REDUCED_MOTION]: true })
  rerender()
  expect(result.current.playing).toBe(false)
  tick(10000)
  expect(result.current.index).toBe(1)
})
