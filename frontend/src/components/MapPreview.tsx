import { useEffect, useRef, useState } from 'react'
import type { MapSongs } from '@/api/types'
import { drawMap, type Size } from '@/map/draw'
import { useDevicePixelRatio } from '@/map/useDevicePixelRatio'
import type { Theme } from '@/theme/palettes'

const ASPECT = 0.625 // height / width

/** The song map, drawn once (no animation): each dot a song, coloured by genre family,
 *  with a faint line to its closest match. */
export function MapPreview({ songs, theme }: { songs: MapSongs; theme: Theme }) {
  const box = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const [size, setSize] = useState<Size>({ width: 640, height: 640 * ASPECT })
  const dpr = useDevicePixelRatio() // sharp on high-density screens, and after moving screens

  useEffect(() => {
    const el = box.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(([entry]) => {
      const width = Math.round(entry.contentRect.width)
      if (width > 0) setSize({ width, height: Math.round(width * ASPECT) })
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
    drawMap(ctx, songs, theme, size)
  }, [songs, theme, size, dpr])

  const count = songs.id.length
  return (
    <div ref={box} className="w-full">
      <canvas
        ref={canvas}
        role="img"
        aria-label={`Map of ${count} songs`}
        className="block w-full"
        style={{ height: size.height }}
      />
    </div>
  )
}
