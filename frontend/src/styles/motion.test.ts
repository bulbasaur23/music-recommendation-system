import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

// The user asked for animations that don't feel laggy: anything that runs on its own (keyframes)
// or follows the pointer across many elements may only change transform and opacity, which the
// browser composites without layout or repaint.
const css = readFileSync(resolve(__dirname, 'segue.css'), 'utf8')
// One-shot, small effects that run once on a user's action may paint: list them here (none today)
const ONE_SHOT = new Set<string>()

function keyframes(): [string, string][] {
  const out: [string, string][] = []
  const re = /@keyframes\s+([\w-]+)\s*\{/g
  let m: RegExpExecArray | null
  while ((m = re.exec(css))) {
    let depth = 1
    let i = re.lastIndex
    while (depth > 0) {
      if (css[i] === '{') depth++
      else if (css[i] === '}') depth--
      i++
    }
    out.push([m[1], css.slice(re.lastIndex, i - 1)])
  }
  return out
}

test('keyframes change only transform and opacity', () => {
  const bad = keyframes()
    .filter(([name]) => !ONE_SHOT.has(name))
    .flatMap(([name, body]) =>
      [...body.matchAll(/([a-z-]+)\s*:/g)].map((p) => p[1]).filter((p) => p !== 'transform' && p !== 'opacity').map((p) => `${name}: ${p}`),
    )
  expect(bad).toEqual([])
})

test('no blur filters (they repaint large areas); the navbar backdrop blur is static', () => {
  const blurs = [...css.matchAll(/(^|[^-])filter:\s*blur\([^)]*\)/gm)].map((m) => m[0].trim())
  expect(blurs).toEqual([])
})

test('transitions never animate filter, and bars grow by transform, not width', () => {
  const transitions = [...css.matchAll(/transition:\s*([^;]+);/g)].map((m) => m[1])
  expect(transitions.filter((t) => /\bfilter\b/.test(t))).toEqual([])
  const fills = [...css.matchAll(/\.part-bars \.fill \{[^}]*\}/g)].map((m) => m[0]).filter((f) => /transition/.test(f))
  expect(fills.length).toBeGreaterThan(0)
  for (const fill of fills) {
    expect(fill).not.toMatch(/transition:[^;]*\bwidth\b/)
    expect(fill).toMatch(/transition:[^;]*\btransform\b/)
  }
})

test('reduced motion also turns off smooth scrolling', () => {
  expect(css).toMatch(/@media \(prefers-reduced-motion: reduce\)\s*\{[^}]*html\s*\{\s*scroll-behavior:\s*auto/)
})

test('a match card stays reachable on the way from the bar to its link (user, 2026-12-19)', () => {
  // the 20 px gap between the bar and the card is bridged, so the row keeps its hover
  expect(css).toMatch(/\.rec-sleeve-slideout::before\s*\{[^}]*content:\s*''[^}]*left:\s*-\d+px/)
  // closing waits 0.3 s, and only visibility (not pointer-events) makes a closed card unreachable
  const closing = css.match(/^\s*\.rec-row:not\(:hover, \.pinned\) \.rec-sleeve-slideout \{([^}]*)\}/m)?.[1] ?? ''
  expect(closing).toMatch(/opacity [\d.]+s ease 0\.3s/)
  expect(closing).toMatch(/visibility 0s linear 0\.\d+s/)
  expect(css).toMatch(/\.rec-sleeve-slideout \{ pointer-events: auto; \}/)
})

test('the bridge never covers the bar, and a closing card never takes hover from another row', () => {
  // the bar paints above its card (z-index 10), so the bridge can't swallow clicks on it
  const bar = css.match(/\.rec-primary-bar \{ position: relative; z-index: (\d+); \}/)
  expect(Number(bar?.[1])).toBeGreaterThan(10)
  // while any row is hovered, the other rows' (closing) cards ignore the pointer
  expect(css).toMatch(/\.recommendations-list:has\(\.rec-row:hover\) \.rec-row:not\(:hover, \.pinned\) \.rec-sleeve-slideout \{ pointer-events: none; \}/)
})

test('without the custom cursor (no mouse, or narrower than 1040 px) every control shows a normal pointer', () => {
  // no custom cursor at all: nothing may stay `cursor: none`
  expect(css).toMatch(/body:not\(\.has-custom-cursor\) \*, body:not\(\.has-custom-cursor\) \{ cursor: auto !important; \}/)
  expect(css).toMatch(/body:not\(\.has-custom-cursor\) :is\(a, button, \[role="button"\], \[role="tab"\], label, summary\) \{ cursor: pointer !important; \}/)
  // custom cursor hidden by width: the same fallback inside the 1040 px query
  const narrow = css.match(/@media \(max-width: 1040px\) \{\s*body \*, body \{ cursor: auto !important; \}\s*body :is\(a, button, \[role="button"\], \[role="tab"\], label, summary\) \{ cursor: pointer !important; \}/)
  expect(narrow).not.toBeNull()
})


// Final review (stage 7)
const rule = (selector: string) => {
  const i = css.lastIndexOf(selector + ' {')
  return i < 0 ? '' : css.slice(i, css.indexOf('}', i))
}

test('review #7: stage 7 controls transition only transform and opacity, never colours', () => {
  for (const sel of ['.preset', '.part-card', '.nav-page-links a']) {
    const t = rule(sel).match(/transition:\s*([^;]+)/)?.[1] ?? ''
    expect(t, sel).not.toMatch(/color|border|background/)
  }
})

test('review #6: the ring\'s note labels stay at 14 px or more at its smallest width', () => {
  const svg = readFileSync(resolve(__dirname, '../components/PitchRing.tsx'), 'utf8')
  const viewBox = Number(svg.match(/const SIZE = (\d+)/)![1])
  const minWidth = Number(rule('.pitch-ring-svg').match(/min-width:\s*(\d+)px/)?.[1] ?? 0)
  expect(rule('.ring-note')).toMatch(/font-size:\s*var\(--fs-small\)/) // 15 px floor
  expect((15 * minWidth) / viewBox).toBeGreaterThanOrEqual(14)
})


test('user (stage 7): no frame around the presets; the search box and the switches line up on the left', () => {
  expect(rule('.preset-bar')).not.toMatch(/border:\s*[^;]*solid/)
  expect(rule('.seek-search-stage')).toMatch(/align-items:\s*flex-start/)
})

test('the navbar underline stretches a wide strip: a 1px one is 20% short at 125% display scaling', () => {
  expect(css).toMatch(/\.nav-underline \{[^}]*width: 100px;/)
  expect(css).toMatch(/\.nav-underline \{[^}]*scaleX\(calc\(var\(--uw, 0\) \/ 100\)\)/)
})

test('with the custom cursor on, no control also shows the browser\'s hand (two cursors at once)', () => {
  const wide = css.match(/@media \(min-width: 1040\.02px\) \{\s*body\.has-custom-cursor :is\(a, button, \[role="button"\], \[role="tab"\], label, summary\) \{ cursor: none !important; \}/)
  expect(wide).not.toBeNull()
})
