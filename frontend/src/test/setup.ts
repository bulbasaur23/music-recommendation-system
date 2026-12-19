import '@testing-library/jest-dom/vitest'
import 'vitest-canvas-mock'
import { cleanup } from '@testing-library/react'
import { afterAll, afterEach, beforeAll } from 'vitest'
import { server } from './server'
import { timing } from '@/api/hooks'

timing.busyRetryMs = 1 // "busy" is retried 3 times, 3 s apart; tests don't wait

/** jsdom has no matchMedia, IntersectionObserver or ResizeObserver: small stubs whose
 *  answers a test can set. */
let mediaAnswers: Record<string, boolean> = {}
export function setMatchMedia(answers: Record<string, boolean>) {
  mediaAnswers = answers
}
window.matchMedia = (query: string) =>
  ({
    matches: mediaAnswers[query] ?? false,
    media: query,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => false,
  }) as MediaQueryList

export const observed: { el: Element; cb: IntersectionObserverCallback }[] = []
class StubIntersectionObserver {
  private cb: IntersectionObserverCallback
  constructor(cb: IntersectionObserverCallback) {
    this.cb = cb
  }
  observe(el: Element) {
    observed.push({ el, cb: this.cb })
  }
  unobserve() {}
  disconnect() {}
  takeRecords() {
    return []
  }
}
window.IntersectionObserver = StubIntersectionObserver as unknown as typeof IntersectionObserver

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }))
afterEach(() => {
  cleanup()
  mediaAnswers = {}
  observed.length = 0
  server.resetHandlers()
})
afterAll(() => server.close())
