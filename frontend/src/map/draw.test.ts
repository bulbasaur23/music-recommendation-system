import { FOUR_SONGS } from '@/test/fixtures'
import { THEMES } from '@/theme/palettes'
import { drawMap } from './draw'

/** A stand-in 2D context that records the stroke colour each time a path is stroked. */
function recordingContext() {
  const strokes: string[] = []
  const ctx = {
    strokeStyle: '',
    fillStyle: '',
    globalAlpha: 1,
    lineWidth: 1,
    clearRect() {},
    beginPath() {},
    moveTo() {},
    lineTo() {},
    arc() {},
    fill() {},
    stroke() {
      strokes.push(String(ctx.strokeStyle))
    },
  }
  return { ctx: ctx as unknown as CanvasRenderingContext2D, strokes }
}

test('closest-match lines use the theme\'s secondary colour, as the style page says (review minor 5)', () => {
  const { ctx, strokes } = recordingContext()
  drawMap(ctx, FOUR_SONGS.songs, THEMES.hashita, { width: 400, height: 300 })
  expect(strokes).toEqual([THEMES.hashita.secondary])
})
