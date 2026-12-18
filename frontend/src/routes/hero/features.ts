/** The seven 'How it works' cards: approved prototype copy (heroref/build_v2.py ROWS). */
export type Feature = {
  tag: string
  code: string
  sub: string
  label: string
  pill: string
  eyebrow: string
  subtitle: string
  stamp: string
  liner: string
  tags: string[]
}

export const FEATURES: Feature[] = [
  {
    tag: 'Search',
    code: 'Step 01 // search • upload',
    sub: 'Start from any song',
    label: 'Find a song',
    pill: '♩ MP3 • M4A • 25 MB',
    eyebrow: 'Search // catalog + iTunes',
    subtitle: 'Or upload a file of your own',
    stamp: '30 s previews',
    liner: 'Songs already in the catalog come back at once. A song we haven’t stored is downloaded from iTunes and analysed first, which took about 3 seconds on the development PC; one analysis runs at a time, so others wait their turn. An uploaded file is analysed for your results and never stored.',
    tags: ['Catalog', 'iTunes', 'Upload'],
  },
  {
    tag: 'Analyse',
    code: 'Step 02 // librosa • CLAP',
    sub: 'Turn the audio into numbers',
    label: 'Measure the sound',
    pill: '♪ 6 parts • 652 numbers',
    eyebrow: 'Analyse // six parts',
    subtitle: 'Long songs are cut into 30-second windows',
    stamp: '22,050 Hz',
    liner: 'librosa measures timbre (MFCCs, spectral shape), rhythm (tempo, beat regularity), harmony (chroma, key) and dynamics (loudness range). CLAP, a model trained on audio and text together, estimates how well each of 18 genre labels fits and sums up the overall sound in 512 numbers.',
    tags: ['Timbre', 'Rhythm', 'Harmony', 'Dynamics', 'Genre', 'Overall sound'],
  },
  {
    tag: 'Recommend',
    code: 'Step 03 // top 10',
    sub: 'Ranked, with the reasons',
    label: 'Get your matches',
    pill: '♫ Closest match first',
    eyebrow: 'Recommend // ten closest',
    subtitle: 'A score for every part of the sound',
    stamp: 'Top 10',
    liner: 'Each match shows its rank, its overall score and how close it is in each of the six parts. Scores are averages of cosine similarities, so even the best match rarely gets near 100%. In the local test catalog of 343 songs, Mr. Blue Sky’s closest match is Golden Slumbers by The Beatles at 45% overall: 85% alike in dynamics, 14% in timbre.',
    tags: ['Rank', 'Score', 'Breakdown'],
  },
  {
    tag: 'Filters',
    code: 'Filters // six switches',
    sub: 'Choose which parts count',
    label: 'Pick the parts',
    pill: '♩ No re-analysis',
    eyebrow: 'Filters // on or off',
    subtitle: 'No new analysis needed',
    stamp: '6 switches',
    liner: 'Only care about rhythm and dynamics? Switch the other four off. The score becomes the average over the parts left on, and the list re-ranks without a new analysis (10 to 20 ms per request in local tests). For uploads and songs outside the catalog, the analysis is kept for one hour.',
    tags: ['Any mix of the six', 'Average of the parts on'],
  },
  {
    tag: 'Map',
    code: 'Map // a sample of the catalog',
    sub: 'Placed by its measurements',
    label: 'See where it sits',
    pill: '♪ Up to 3,000 dots',
    eyebrow: 'Map // t-SNE layout',
    subtitle: 'Redrawn after every catalog update',
    stamp: '2D',
    liner: 'Songs with similar measurements tend to sit near each other, coloured by genre. A flat map can’t keep every distance, so a song’s closest match can land far away; a faint line joins the two. Each new layout is aligned to the previous one, so most songs stay roughly in place between updates.',
    tags: ['Genre colours', 'Closest-match lines'],
  },
  {
    tag: 'Listen',
    code: 'Player // Apple previews',
    sub: 'One preview plays at a time',
    label: 'Play a preview',
    pill: '♫ 30 s • Apple Music',
    eyebrow: 'Listen // previews from Apple',
    subtitle: 'Played straight from Apple’s servers',
    stamp: 'No audio hosted',
    liner: 'Matches come with Apple’s 30-second preview and a link to the full song on Apple Music, when Apple provides them. Preview links expire now and then; when one does, the site asks iTunes for a fresh link, and hides the player if that fails.',
    tags: ['Preview', 'Apple Music link'],
  },
  {
    tag: 'Catalog',
    code: 'Crawl // every 6 hours',
    sub: 'New releases, charts, back catalog',
    label: 'A growing catalog',
    pill: '♩ Cap: 80,000 songs',
    eyebrow: 'Catalog // English-language music',
    subtitle: 'Charts from six English-speaking stores',
    stamp: 'US • GB • CA • AU • IE • NZ',
    liner: 'Once the site is deployed, a crawl runs every six hours and adds up to 300 songs per run: new releases from 150 well-known artists, chart songs and older songs. Above 95% of the cap, the least recently used songs are removed until the catalog is back at 90%, except songs that charted in the last 14 days, releases from the last 90 days, songs users added in the last 30 days and each famous artist’s top 10.',
    tags: ['New releases', 'Charts', 'Back catalog'],
  },
]
