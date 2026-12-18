import { ApiError } from '@/api/client'
import { useMap } from '@/api/hooks'
import { MapPreview } from '@/components/MapPreview'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import { FAMILY_LABELS, type Family } from '@/theme/families'
import { ColourSwitcher } from '@/site/ColourSwitcher'
import { useTheme } from '@/theme/useTheme'

/** A page for comparing the three palettes on every kind of element the site uses,
 *  including the real song map, until the user picks one. */
export default function Style() {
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
        <h1 className="text-4xl font-semibold">Style</h1>
        <p className="max-w-prose text-muted-foreground">
          Three palettes from the same three colours, each with a different main colour. Pick one to see every part of the site in it.
        </p>
        <ColourSwitcher />
      </header>

      <section aria-labelledby="palette" className="space-y-6">
        <h2 id="palette" className="text-2xl font-semibold">
          {theme.label}
        </h2>
        <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3">
          {theme.source.map((colour, i) => (
            <li key={colour} className="space-y-2">
              <div className="aspect-square rounded-lg ring-1 ring-border" style={{ background: colour }} />
              <p>{theme.sourceNames[i]}</p>
              <p className="text-sm text-muted-foreground">{colour}</p>
            </li>
          ))}
        </ul>
        <h3 className="text-lg font-semibold">How the site uses it</h3>
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {roles.map(([role, colour]) => (
            <li key={role} className="flex items-center gap-3">
              <span className="size-8 shrink-0 rounded-md ring-1 ring-border" style={{ background: colour }} />
              <span>
                {role}
                <span className="block text-sm text-muted-foreground">{colour}</span>
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="type" className="space-y-4">
        <h2 id="type" className="text-2xl font-semibold">
          Type
        </h2>
        <p className="font-heading text-5xl leading-tight font-semibold">Every song has a place on the map.</p>
        <p className="font-heading text-2xl">Songs that sound like Mr. Blue Sky</p>
        <p className="max-w-prose">
          Search for a song or upload one. We listen to its sound, not its tags, and show the songs closest to
          it: by timbre, rhythm, harmony, dynamics, genre and overall sound.
        </p>
        <p className="max-w-prose text-sm text-muted-foreground">
          Bricolage Grotesque for headings, Atkinson Hyperlegible for everything else.
        </p>
      </section>

      <section aria-labelledby="controls" className="space-y-6">
        <h2 id="controls" className="text-2xl font-semibold">
          Controls
        </h2>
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
        <p className="text-sm text-muted-foreground">Press Tab to see the focus outline.</p>
      </section>

      <section aria-labelledby="families" className="space-y-4">
        <h2 id="families" className="text-2xl font-semibold">
          Genre families
        </h2>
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
        <h2 id="map" className="text-2xl font-semibold">
          The map
        </h2>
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
      <figcaption className="text-sm text-muted-foreground">
        {songs.id.length === total ? `All ${total} songs` : `${songs.id.length} of ${total} songs`}
        {computed_at ? `, laid out ${new Date(computed_at).toLocaleString()}` : ''}. Each dot is a song; the
        line goes to its closest match.
      </figcaption>
    </figure>
  )
}
