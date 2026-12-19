import { useEffect, useRef } from 'react'
import { useMediaQuery, useReducedMotion } from './useMediaQuery'

export const FINE_POINTER = '(hover: hover) and (pointer: fine)'

const place = (el: HTMLElement, x: number, y: number) => {
  el.style.transform = `translate3d(${x}px, ${y}px, 0) translate(-50%, -50%)`
}

/** The prototype's cursor: a dot on the pointer and a ring that follows it, labelled by
 *  the nearest `data-cursor` element. Mouse devices only. It moves with transforms on its
 *  own layer and animates only while the ring is catching up, so it costs nothing when
 *  the mouse is still. */
export function Cursor() {
  const fine = useMediaQuery(FINE_POINTER)
  const reduce = useReducedMotion()
  const dot = useRef<HTMLDivElement>(null)
  const ring = useRef<HTMLDivElement>(null)
  const label = useRef<HTMLSpanElement>(null)

  useEffect(() => {
    if (!fine || !dot.current || !ring.current || !label.current) return
    const d = dot.current, r = ring.current, l = label.current
    const body = document.body
    let mx = 0, my = 0, rx = 0, ry = 0, last = 0, running = false, seen = false, frameId = 0
    body.classList.add('cursor-hidden', 'has-custom-cursor')

    function frame(now: number) {
      const dt = last ? Math.min(now - last, 64) : 16.7
      last = now
      // Close 35% of the gap per 60 Hz frame, scaled so it feels the same at any frame rate
      const k = reduce ? 1 : 1 - Math.pow(0.65, dt / 16.7)
      rx += (mx - rx) * k
      ry += (my - ry) * k
      place(d, mx, my)
      place(r, rx, ry)
      if (Math.abs(mx - rx) + Math.abs(my - ry) > 0.2) frameId = requestAnimationFrame(frame)
      else {
        running = false
        last = 0
      }
    }
    const onMove = (e: PointerEvent) => {
      if (e.pointerType && e.pointerType !== 'mouse') return
      mx = e.clientX
      my = e.clientY
      if (!seen) {
        rx = mx
        ry = my
        seen = true
      }
      body.classList.remove('cursor-hidden')
      if (!running) {
        running = true
        frameId = requestAnimationFrame(frame)
      }
    }
    const onLeave = () => body.classList.add('cursor-hidden')
    const onOver = (e: MouseEvent) => {
      const target = e.target instanceof Element ? e.target : null
      body.classList.toggle('cursor-native', !!target?.closest('input, textarea'))
      const el = target?.closest('[data-cursor]')
      body.classList.toggle('cursor-active', !!el)
      if (el) l.textContent = el.getAttribute('data-cursor')
    }
    window.addEventListener('pointermove', onMove, { passive: true })
    document.documentElement.addEventListener('mouseleave', onLeave)
    document.addEventListener('mouseover', onOver)
    return () => {
      cancelAnimationFrame(frameId)
      window.removeEventListener('pointermove', onMove)
      document.documentElement.removeEventListener('mouseleave', onLeave)
      document.removeEventListener('mouseover', onOver)
      body.classList.remove('cursor-hidden', 'cursor-active', 'cursor-native', 'has-custom-cursor')
    }
  }, [fine, reduce])

  if (!fine) return null
  return (
    <div data-testid="cursor" aria-hidden="true">
      <div className="cursor-dot" ref={dot} />
      <div className="cursor-ring" ref={ring} data-testid="cursor-ring">
        <span className="cursor-text" ref={label}>
          LISTEN
        </span>
      </div>
    </div>
  )
}
