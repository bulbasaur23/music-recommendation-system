import { act, fireEvent, screen } from '@testing-library/react'
import { renderWithProviders } from '@/test/render'
import { setMatchMedia } from '@/test/setup'
import { HeroSection } from './HeroSection'
import { STEPS } from './steps'

const note = () => screen.getByRole('status')

test('title, eyebrow and the intro note', () => {
  renderWithProviders(<HeroSection />)
  expect(screen.getByRole('heading', { level: 1, name: 'SEGUE' })).toBeInTheDocument()
  expect(screen.getByText('Recommendations from the audio itself')).toBeInTheDocument()
  expect(note()).toHaveTextContent('How a search works')
})

test.each(['mouseEnter', 'focus', 'click'] as const)('%s on a step shows its note', (how) => {
  setMatchMedia({ '(prefers-reduced-motion: reduce)': true })
  renderWithProviders(<HeroSection />)
  const button = screen.getByRole('button', { name: 'Analyse' })
  act(() => {
    fireEvent[how](button)
  })
  expect(note()).toHaveTextContent(STEPS[1].title)
  expect(note()).toHaveTextContent(STEPS[1].text)
  expect(button).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('button', { name: 'Search' })).toHaveAttribute('aria-pressed', 'false')
})

test('with motion the note fades and then changes', () => {
  vi.useFakeTimers()
  renderWithProviders(<HeroSection />)
  act(() => {
    fireEvent.click(screen.getByRole('button', { name: 'Recommend' }))
  })
  expect(note()).toHaveTextContent('How a search works') // still fading out
  act(() => vi.advanceTimersByTime(150))
  expect(note()).toHaveTextContent(STEPS[2].title)
  vi.useRealTimers()
})

test('a step never scrolls the page', () => {
  const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  const into = vi.fn()
  Element.prototype.scrollIntoView = into
  renderWithProviders(<HeroSection />)
  fireEvent.click(screen.getByRole('button', { name: 'Search' }))
  expect(scrollTo).not.toHaveBeenCalled()
  expect(into).not.toHaveBeenCalled()
  expect(window.location.hash).toBe('')
  scrollTo.mockRestore()
})

test('the scroll cue leads to the cards', () => {
  renderWithProviders(<HeroSection />)
  expect(screen.getByRole('link', { name: 'How it works' })).toHaveAttribute('href', '#features')
})

test('with reduced motion the title does not drift on scroll', () => {
  setMatchMedia({ '(prefers-reduced-motion: reduce)': true })
  renderWithProviders(<HeroSection />)
  act(() => {
    window.dispatchEvent(new Event('scroll'))
  })
  expect(screen.getByRole('heading', { level: 1 }).style.transform).toBe('')
})

test('turning on reduced motion mid-fade leaves the note fully visible', () => {
  const view = renderWithProviders(<HeroSection />)
  fireEvent.mouseEnter(screen.getByRole('button', { name: 'Analyse' })) // starts a fade
  setMatchMedia({ '(prefers-reduced-motion: reduce)': true })
  view.rerender(<HeroSection />)
  fireEvent.mouseEnter(screen.getByRole('button', { name: 'Recommend' }))
  expect(note()).toHaveTextContent(STEPS[2].title)
  expect(note()).toHaveStyle({ opacity: '1' })
})

test('turning on reduced motion mid-scroll puts the title back and drops the queued frame (review item 7)', () => {
  const frames: FrameRequestCallback[] = []
  const raf = vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => frames.push(cb))
  Object.defineProperty(window, 'scrollY', { value: 200, configurable: true })
  try {
    const view = renderWithProviders(<HeroSection />)
    const title = screen.getByRole('heading', { level: 1 })
    act(() => {
      window.dispatchEvent(new Event('scroll'))
    })
    act(() => frames.splice(0).forEach((f) => f(0)))
    expect(title.style.transform).toBe('translate3d(0, 24px, 0)')
    act(() => {
      window.dispatchEvent(new Event('scroll')) // queues another frame
    })
    setMatchMedia({ '(prefers-reduced-motion: reduce)': true })
    view.rerender(<HeroSection />)
    expect(title.style.transform).toBe('')
    act(() => frames.splice(0).forEach((f) => f(0))) // frames queued before the switch
    expect(title.style.transform).toBe('')
  } finally {
    raf.mockRestore()
    Object.defineProperty(window, 'scrollY', { value: 0, configurable: true })
  }
})
