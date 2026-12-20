import { ApiError } from '@/api/client'
import { useMap } from '@/api/hooks'
import { MapPreview } from '@/components/MapPreview'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import { ColourSwitcher } from '@/site/ColourSwitcher'
import { FAMILY_LABELS, type Family } from '@/theme/families'
import { useTheme } from '@/theme/useTheme'

/** Settings: the site's colours, then the style guide (every colour role, the fonts, the
 *  controls, the genre colours and the real song map) in the chosen palette. */
export default function Settings() {
  const { theme } = useTheme()
  const roles: [string, string][] = [
    ['Page', theme.bgPage],
    ['Text and match lines', theme.ink],
    ['Quieter text', theme.inkMuted],
    ['Buttons and card faces', theme.boxBg],
    ['Text on buttons', theme.boxInk],
    ['Paper (sleeves, the sheet)', theme.sleevePaper],
    ['Chart: your song', theme.chartYou],
    ['Chart: the match', theme.chartMatch],
  ]

  return (
    <main className="mx-auto max-w-5xl space-y-16 px-6 py-12">
      <header className="space-y-4">
        <h1 className="font-heading text-4xl font-normal">Settings</h1>
      </header>

      <section aria-labelledby="colours" className="space-y-4">
        <h2 id="colours" className="font-heading text-2xl font-normal">
          Colours
        </h2>
        <p className="max-w-prose text-muted-foreground">
          Three palettes from the same three colours, each led by a different one. This browser keeps your choice for your next visit.
        </p>
        <ColourSwitcher label="Colours" />
      </section>

      <h2 className="border-t border-border pt-10 font-heading text-2xl font-normal">Style guide</h2>

      <section aria-labelledby="palette" className="space-y-6">
        <h3 id="palette" className="font-heading text-xl font-normal">
          {theme.label}
        </h3>
        <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3">
          {theme.source.map((colour, i) => (
            <li key={colour} className="space-y-2">
              <div className="aspect-square rounded-lg ring-1 ring-border" style={{ background: colour }} />
              <p>{theme.sourceNames[i]}</p>
              <p className="text-[length:var(--fs-data)] text-muted-foreground">{colour}</p>
            </li>
          ))}
        </ul>
        <h4 className="font-heading text-lg font-normal">How the site uses it</h4>
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {roles.map(([role, colour]) => (
            <li key={role} className="flex items-center gap-3">
              <span className="size-8 shrink-0 rounded-md ring-1 ring-border" style={{ background: colour }} />
              <span>
                {role}
                <span className="block text-[length:var(--fs-data)] text-muted-foreground">{colour}</span>
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="type" className="space-y-4">
        <h3 id="type" className="font-heading text-xl font-normal">
          Type
        </h3>
        <p className="font-heading text-5xl leading-tight font-semibold">Every song has a place on the map.</p>
        <p className="font-heading text-2xl">Songs that sound like Mr. Blue Sky</p>
        <p className="max-w-prose">
          Search for a song or upload one. We listen to its sound, not its tags, and show the songs closest to
          it: by timbre, rhythm, harmony, dynamics, genre and overall sound.
        </p>
        <ul aria-label="Type" className="space-y-2">
          <li>
            <span className="font-heading text-xl">Playfair Display</span>
            <span className="block text-muted-foreground">Headings. One weight, normal spacing, sentence case.</span>
          </li>
          <li>
            <span className="text-xl">Fraunces</span>
            <span className="block text-muted-foreground">Reading text, 18 px and up; its optical sizes keep small text sturdy.</span>
          </li>
          <li>
            <span className="text-[length:var(--fs-lead)] [font-family:var(--font-data)]">Instrument Sans</span>
            <span className="block text-muted-foreground">Controls, numbers and data, 14 px and up.</span>
          </li>
        </ul>
      </section>

      <section aria-labelledby="controls" className="space-y-6">
        <h3 id="controls" className="font-heading text-xl font-normal">
          Controls
        </h3>
        <div className="flex flex-wrap gap-3">
          <Button>Find similar songs</Button>
          <Button variant="outline">Upload a song</Button>
          <Button disabled>Analysing…</Button>
        </div>
        <div className="max-w-sm space-y-2">
          <label htmlFor="style-search" className="block">
            Search for a song
          </label>
          <Input id="style-search" placeholder="Song or artist" />
        </div>
        <div className="flex items-center gap-3">
          <Switch id="style-timbre" defaultChecked />
          <label htmlFor="style-timbre">Timbre</label>
        </div>
        <p className="text-[length:var(--fs-data)] text-muted-foreground">Press Tab to see the focus outline.</p>
      </section>

      <section aria-labelledby="families" className="space-y-4">
        <h3 id="families" className="font-heading text-xl font-normal">
          Genre families
        </h3>
        <ul className="flex flex-wrap gap-x-6 gap-y-2">
          {(Object.entries(FAMILY_LABELS) as [Family, string][]).map(([family, label]) => (
            <li key={family} className="flex items-center gap-2">
              <span className="size-3 rounded-full" style={{ background: theme.families[family] }} />
              {label}
            </li>
          ))}
          <li className="flex items-center gap-2">
            <span className="size-3 rounded-full" style={{ background: theme.other }} />
            Other
          </li>
        </ul>
      </section>

      <section aria-labelledby="map" className="space-y-4">
        <h3 id="map" className="font-heading text-xl font-normal">
          The map
        </h3>
        <SongMap />
      </section>
    </main>
  )
}

function SongMap() {
  const { theme } = useTheme()
  const map = useMap()

  if (map.isPending) return <p className="text-muted-foreground">Loading the map…</p>
  if (map.isError) {
    const message = map.error instanceof ApiError ? map.error.message : "We couldn't load the map."
    return <p>{message}</p>
  }
  const { songs, total, computed_at } = map.data
  if (songs.id.length === 0) {
    // Fewer than 10 songs: t-SNE needs at least 10 (MIN_LAYOUT_SONGS). Otherwise the worker
    // just hasn't laid this catalog out yet (first run, or right after a feature change).
    return (
      <p className="text-muted-foreground">
        {total < 10
          ? 'The map appears once the catalog has 10 songs.'
          : `The catalog has ${total} songs, but the map hasn't been laid out yet. The worker draws it after its next crawl.`}
      </p>
    )
  }
  return (
    <figure className="space-y-3">
      <div className="rounded-xl p-2 ring-1 ring-border">
        <MapPreview songs={songs} theme={theme} />
      </div>
      <figcaption className="text-[length:var(--fs-data)] text-muted-foreground">
        {songs.id.length === total ? `All ${total} songs` : `${songs.id.length} of ${total} songs`}
        {computed_at ? `, laid out ${new Date(computed_at).toLocaleString()}` : ''}. Each dot is a song; the
        line goes to its closest match.
      </figcaption>
    </figure>
  )
}
