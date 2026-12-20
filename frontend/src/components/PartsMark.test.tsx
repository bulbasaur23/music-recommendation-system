import { render } from '@testing-library/react'
import { PartsMark } from './PartsMark'

const bars = (c: HTMLElement) => Array.from(c.querySelectorAll<HTMLElement>('.parts-mark-bar'))

test('six bars, one per part, at fixed heights without scores', () => {
  const { container } = render(<PartsMark />)
  expect(bars(container)).toHaveLength(6)
  expect(container.firstElementChild).not.toHaveAttribute('data-ready')
  expect(bars(container).map((b) => b.style.getPropertyValue('--h'))).toEqual(['0.55', '0.8', '0.45', '0.95', '0.6', '0.7'])
})

test('with scores the bars take them, in the parts order, never below 0.18', () => {
  const scores = { timbre: 0.143, rhythm: 0.584, harmony: 0.419, dynamics: 0.854, genre: 0.05, clap: -0.2 }
  const { container } = render(<PartsMark scores={scores} />)
  expect(container.firstElementChild).toHaveAttribute('data-ready', 'true')
  expect(bars(container).map((b) => b.style.getPropertyValue('--h'))).toEqual(['0.18', '0.584', '0.419', '0.854', '0.18', '0.18'])
})

test('the mark is decoration: hidden from screen readers', () => {
  const { container } = render(<PartsMark />)
  expect(container.firstElementChild).toHaveAttribute('aria-hidden', 'true')
})
