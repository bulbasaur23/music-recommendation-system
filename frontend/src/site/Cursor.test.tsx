import { act, fireEvent, render, screen } from '@testing-library/react'
import { setMatchMedia } from '@/test/setup'
import { Cursor, FINE_POINTER } from './Cursor'

test('no custom cursor on touch screens', () => {
  setMatchMedia({ [FINE_POINTER]: false })
  render(<Cursor />)
  expect(screen.queryByTestId('cursor')).not.toBeInTheDocument()
})

test('on a mouse device the ring shows the label of what it is over', () => {
  setMatchMedia({ [FINE_POINTER]: true })
  render(
    <>
      <Cursor />
      <button type="button" data-cursor="PLAY">
        Play
      </button>
    </>,
  )
  const cursor = screen.getByTestId('cursor')
  expect(cursor).toHaveAttribute('aria-hidden', 'true')
  fireEvent.mouseOver(screen.getByRole('button', { name: 'Play' }))
  expect(cursor).toHaveTextContent('PLAY')
  expect(document.body).toHaveClass('cursor-active')
})

test('with reduced motion the ring jumps to the pointer (no trail)', () => {
  setMatchMedia({ [FINE_POINTER]: true, '(prefers-reduced-motion: reduce)': true })
  const frames: FrameRequestCallback[] = []
  const raf = vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
    frames.push(cb)
    return frames.length
  })
  render(<Cursor />)
  act(() => {
    window.dispatchEvent(new PointerEvent('pointermove', { clientX: 300, clientY: 200, pointerType: 'mouse' }))
  })
  act(() => frames.shift()?.(16))
  expect(screen.getByTestId('cursor-ring').style.transform).toContain('translate3d(300px, 200px, 0)')
  expect(frames).toHaveLength(0) // no further frames: it got there in one step
  raf.mockRestore()
})

test('leaving cancels a pending animation frame', () => {
  setMatchMedia({ [FINE_POINTER]: true })
  vi.spyOn(window, 'requestAnimationFrame').mockImplementation(() => 42)
  const cancel = vi.spyOn(window, 'cancelAnimationFrame').mockImplementation(() => {})
  const view = render(<Cursor />)
  act(() => {
    window.dispatchEvent(new PointerEvent('pointermove', { clientX: 10, clientY: 10, pointerType: 'mouse' }))
  })
  view.unmount()
  expect(cancel).toHaveBeenCalledWith(42)
  vi.restoreAllMocks()
})
