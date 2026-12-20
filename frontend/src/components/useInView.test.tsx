import { act, render, screen } from '@testing-library/react'
import { REDUCED_MOTION } from '@/site/useMediaQuery'
import { observed, setMatchMedia } from '@/test/setup'
import { useInView } from './useInView'

function Probe() {
  const [ref, seen] = useInView<HTMLDivElement>()
  return <div ref={ref} data-testid="probe" data-seen={seen ? 'true' : 'false'} />
}
const report = (isIntersecting: boolean) =>
  act(() => {
    const o = observed.at(-1)!
    o.cb([{ isIntersecting, target: o.el } as unknown as IntersectionObserverEntry], {} as IntersectionObserver)
  })

afterEach(() => setMatchMedia({}))

test('not seen until the observer reports it on screen, then seen for good', () => {
  render(<Probe />)
  expect(screen.getByTestId('probe')).toHaveAttribute('data-seen', 'false')
  report(false)
  expect(screen.getByTestId('probe')).toHaveAttribute('data-seen', 'false')
  report(true)
  expect(screen.getByTestId('probe')).toHaveAttribute('data-seen', 'true')
  report(false) // once: scrolling away doesn't hide it again
  expect(screen.getByTestId('probe')).toHaveAttribute('data-seen', 'true')
})

test('under reduced motion it counts as seen at once', () => {
  setMatchMedia({ [REDUCED_MOTION]: true })
  render(<Probe />)
  expect(screen.getByTestId('probe')).toHaveAttribute('data-seen', 'true')
})

test('without IntersectionObserver it counts as seen at once', () => {
  const saved = window.IntersectionObserver
  // @ts-expect-error: a browser without it
  delete window.IntersectionObserver
  try {
    render(<Probe />)
    expect(screen.getByTestId('probe')).toHaveAttribute('data-seen', 'true')
  } finally {
    window.IntersectionObserver = saved
  }
})


test('review #4: content taller than the screen can still count as seen: no ratio threshold, a margin instead', () => {
  const saved = window.IntersectionObserver
  const options: (IntersectionObserverInit | undefined)[] = []
  window.IntersectionObserver = class {
    constructor(_cb: IntersectionObserverCallback, o?: IntersectionObserverInit) {
      options.push(o)
    }
    observe() {}
    unobserve() {}
    disconnect() {}
    takeRecords() {
      return []
    }
  } as unknown as typeof IntersectionObserver
  try {
    render(<Probe />)
    expect(options).toHaveLength(1)
    expect(options[0]?.threshold ?? 0).toBe(0)
    expect(options[0]?.rootMargin).toMatch(/-\d+%/) // starts a little before the bottom edge
  } finally {
    window.IntersectionObserver = saved
  }
})
