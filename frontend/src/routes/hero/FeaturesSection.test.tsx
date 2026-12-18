import { act, fireEvent, screen, within } from '@testing-library/react'
import { renderWithProviders } from '@/test/render'
import { observed, setMatchMedia } from '@/test/setup'
import { FEATURES } from './features'
import { FeaturesSection } from './FeaturesSection'

const cards = () => within(screen.getByRole('list', { name: 'How it works' })).getAllByRole('listitem')

test('seven cards in order, each with its details readable without hover', () => {
  renderWithProviders(<FeaturesSection />)
  expect(screen.getByRole('heading', { level: 2, name: 'How it works' })).toBeInTheDocument()
  expect(cards().map((c) => within(c).getByRole('heading', { level: 3 }).textContent)).toEqual([
    'Find a song', 'Measure the sound', 'Get your matches', 'Pick the parts', 'See where it sits', 'Play a preview', 'A growing catalog',
  ])
  cards().forEach((card, i) => {
    expect(card).toHaveTextContent(FEATURES[i].liner)
    for (const tag of FEATURES[i].tags) expect(within(card).getByText(tag)).toBeInTheDocument()
  })
})

test('cards alternate sides like the prototype', () => {
  renderWithProviders(<FeaturesSection />)
  expect(cards()[0]).toHaveClass('row-left')
  expect(cards()[1]).toHaveClass('row-right')
})

test('with reduced motion every card is visible at once', () => {
  setMatchMedia({ '(prefers-reduced-motion: reduce)': true })
  renderWithProviders(<FeaturesSection />)
  for (const card of cards()) expect(card).toHaveClass('in-view')
})

test('otherwise a card fades in when it scrolls into view', () => {
  renderWithProviders(<FeaturesSection />)
  const first = cards()[0]
  expect(first).not.toHaveClass('in-view')
  const entry = observed.find((o) => o.el === first)!
  act(() => entry.cb([{ target: first, isIntersecting: true, boundingClientRect: { top: 100 } } as unknown as IntersectionObserverEntry], {} as IntersectionObserver))
  expect(first).toHaveClass('in-view')
})

test('keyboard: focusing a card opens its details, Escape closes them', () => {
  renderWithProviders(<FeaturesSection />)
  const card = cards()[2]
  const face = within(card).getByRole('button', { name: /Get your matches/ })
  act(() => face.focus())
  expect(card).toHaveClass('open')
  expect(face).toHaveAttribute('aria-expanded', 'true')
  fireEvent.keyDown(face, { key: 'Escape' })
  expect(card).not.toHaveClass('open')
  act(() => face.blur())
  expect(face).toHaveAttribute('aria-expanded', 'false')
})

test('mouse: pressing a card title opens it and leaves it open (focus and click come together)', () => {
  renderWithProviders(<FeaturesSection />)
  const face = screen.getByRole('button', { name: /Get your matches/ })
  fireEvent.pointerDown(face)
  act(() => face.focus())
  fireEvent.click(face)
  expect(face).toHaveAttribute('aria-expanded', 'true')
  fireEvent.click(face) // a second press while it's open closes it
  expect(face).toHaveAttribute('aria-expanded', 'false')
})

test('cards carry no label patch next to the title (user, 2026-12-19)', () => {
  const { container } = renderWithProviders(<FeaturesSection />)
  expect(container.querySelector('.tempo-pill')).toBeNull()
  expect(screen.queryByText('♪ 6 parts • 652 numbers')).toBeNull()
})
