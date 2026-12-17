import { act, renderHook } from '@testing-library/react'
import { useDevicePixelRatio } from './useDevicePixelRatio'

/** jsdom has no matchMedia: a stub that keeps the change listener so the test can fire it. */
function stubMatchMedia() {
  let fire: (() => void) | undefined
  const queries: string[] = []
  vi.stubGlobal('matchMedia', (query: string) => {
    queries.push(query)
    return {
      media: query,
      matches: true,
      addEventListener: (_: string, fn: () => void) => (fire = fn),
      removeEventListener: () => (fire = undefined),
    }
  })
  return { fire: () => fire?.(), queries }
}

afterEach(() => {
  vi.unstubAllGlobals()
  Object.defineProperty(window, 'devicePixelRatio', { value: 1, configurable: true })
})

test('follows the window to a screen with another pixel density (review minor 8)', () => {
  Object.defineProperty(window, 'devicePixelRatio', { value: 1, configurable: true })
  const media = stubMatchMedia()
  const { result } = renderHook(() => useDevicePixelRatio())
  expect(result.current).toBe(1)
  expect(media.queries.at(-1)).toBe('(resolution: 1dppx)')

  Object.defineProperty(window, 'devicePixelRatio', { value: 2, configurable: true })
  act(() => media.fire())
  expect(result.current).toBe(2)
  expect(media.queries.at(-1)).toBe('(resolution: 2dppx)') // listens again at the new density
})
