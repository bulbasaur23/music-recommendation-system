import { useEffect, useRef, useState } from 'react'
import type { MapSongs } from '@/api/types'
import { dotRadius, type Size, toCanvas } from '@/map/draw'
import { useDevicePixelRatio } from '@/map/useDevicePixelRatio'
import type { Theme } from '@/theme/palettes'
import { useTheme } from '@/theme/useTheme'

export type Point = { x: number; y: number }

/** The catalog faintly, the example and lines to its matches on top. */
function drawExample(ctx: CanvasRenderingContext2D, songs: MapSongs, example: Point, matches: Point[], theme: Theme, size: Size) {
  ctx.clearRect(0, 0, size.width, size.height)
  ctx.fillStyle = theme.sleeveMuted
  ctx.globalAlpha = 0.3
  const r = dotRadius(songs.id.length)
  ctx.beginPath()
  songs.id.forEach((_, i) => {
    const [x, y] = toCanvas(songs.x[i], songs.y[i], size)
    ctx.moveTo(x + r, y)
    ctx.arc(x, y, r, 0, Math.PI * 2)
  })
  ctx.fill()
  ctx.globalAlpha = 1
  const [ex, ey] = toCanvas(example.x, example.y, size)
  ctx.strokeStyle = theme.sleeveInk
  ctx.lineWidth = 1.2
  for (const m of matches) {
    const [x, y] = toCanvas(m.x, m.y, size)
    ctx.beginPath()
    ctx.moveTo(ex, ey)
    ctx.lineTo(x, y)
    ctx.stroke()
    ctx.fillStyle = theme.chartMatch
    ctx.beginPath()
    ctx.arc(x, y, 4, 0, Math.PI * 2)
    ctx.fill()
  }
  ctx.fillStyle = theme.chartYou
  ctx.strokeStyle = theme.sleevePaper
  ctx.lineWidth = 2
  ctx.beginPath()
  ctx.arc(ex, ey, 6.5, 0, Math.PI * 2)
  ctx.fill()
  ctx.stroke()
}

export function MiniMap({ songs, example, matches, label }: { songs: MapSongs; example: Point; matches: Point[]; label: string }) {
  const { theme } = useTheme()
  const canvas = useRef<HTMLCanvasElement>(null)
  const [size, setSize] = useState<Size>({ width: 400, height: 300 })
  const dpr = useDevicePixelRatio()
  useEffect(() => {
    const el = canvas.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(([entry]) => {
      const width = Math.round(entry.contentRect.width)
      if (width > 0) setSize({ width, height: Math.round((width * 3) / 4) })
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [])
  useEffect(() => {
    const el = canvas.current
    const ctx = el?.getContext('2d')
    if (!el || !ctx) return
    el.width = Math.round(size.width * dpr)
    el.height = Math.round(size.height * dpr)
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    drawExample(ctx, songs, example, matches, theme, size)
  }, [songs, example, matches, theme, size, dpr])
  return <canvas className="mini-map" ref={canvas} role="img" aria-label={label} />
}
