/** The glossary's words. Each entry says it simply, then in musical and technical terms, then
 *  where the site shows it. Facts come from the backend: `app/audio/features.py` (the
 *  measurements), `app/audio/keys.py` (key), `app/similarity/` (scores, percentiles, map). */
export type Entry = { id: string; term: string; simple: string; exact: string; where: string }

export const GLOSSARY: { title: string; entries: Entry[] }[] = [
  {
    title: 'The six parts',
    entries: [
      {
        id: 'timbre',
        term: 'Timbre',
        simple: 'The colour of a sound: why a piano and a guitar playing the same note still sound different. Said “TAM-ber”.',
        exact: '55 numbers on the shape of the frequencies: MFCCs (a compact description of that shape), brightness, spread, contrast between peaks and gaps, and how noisy the sound is.',
        where: 'The Timbre switch on the search page, and “Why they match”.',
      },
      {
        id: 'rhythm',
        term: 'Rhythm',
        simple: 'How fast a song moves, how hard its beat hits, and how steady that beat is.',
        exact: '21 numbers: tempo, the strength and rate of note starts (onsets), how evenly the beats are spaced, and a tempogram, which shows which speeds repeat in the music.',
        where: 'The Rhythm switch, and “Why they match”.',
      },
      {
        id: 'harmony',
        term: 'Harmony',
        simple: 'Which notes and chords a song is built from. The same chords played higher or lower still count as alike.',
        exact: '38 numbers: chroma (how much of each of the 12 notes is heard, counted from the song’s own key note), tonnetz (how the chords relate), major or minor, and key clarity.',
        where: 'The Harmony switch, and “Why they match”.',
      },
      {
        id: 'dynamics',
        term: 'Dynamics',
        simple: 'How loud a song is, and how much its loudness moves between quiet and loud.',
        exact: '8 numbers from the RMS level (the average strength of the signal) over time, including the loudness range and how far the peaks stand above the average.',
        where: 'The Dynamics switch, and “Why they match”.',
      },
      {
        id: 'genre',
        term: 'Genre',
        simple: 'The style a listening model thinks it hears. It’s a guess from the sound alone, so it can differ from the shop’s label.',
        exact: 'CLAP, a neural network trained on sounds paired with descriptions, scores the audio against 18 genre names it was never specially trained to sort (zero-shot).',
        where: 'The Genre switch, and the Facts tab of a comparison.',
      },
      {
        id: 'overall-sound',
        term: 'Overall sound',
        simple: 'The model’s impression of the whole recording at once: the mood and mix that the other five parts miss.',
        exact: 'CLAP’s audio embedding: 512 numbers that place recordings that sound related near each other. The single numbers have no names.',
        where: 'The Overall sound switch, and “Why they match”.',
      },
    ],
  },
  {
    title: 'The measurements',
    entries: [
      {
        id: 'tempo',
        term: 'Tempo',
        simple: 'The speed of the beat: roughly how often you’d tap your foot in a minute.',
        exact: 'Beats per minute (BPM), estimated from the pattern of note starts. The estimate can land on half or double the speed you’d tap.',
        where: 'The comparison chart, and the Facts tab.',
      },
      {
        id: 'beat-strength',
        term: 'Beat strength',
        simple: 'How sharply new sounds hit. Drums score high; slow strings score low.',
        exact: 'The average onset strength: how much the spectrum jumps from one moment to the next. It has no unit.',
        where: 'The comparison chart.',
      },
      {
        id: 'brightness',
        term: 'Brightness',
        simple: 'Whether a song leans towards high, crisp sounds or low, warm ones.',
        exact: 'The spectral centroid in hertz (Hz): the balance point of all the frequencies heard.',
        where: 'The comparison chart.',
      },
      {
        id: 'loudness',
        term: 'Loudness',
        simple: 'How loud the recording itself is, before you touch the volume.',
        exact: 'The average RMS level in decibels (dB). The numbers are negative, and closer to zero is louder: −10 dB is louder than −20 dB.',
        where: 'The comparison chart.',
      },
      {
        id: 'loudness-range',
        term: 'Loudness range',
        simple: 'The distance between a song’s quiet moments and its loud ones.',
        exact: 'The gap in decibels between the 5th and 95th percentile of the level, so one stray silence or bang doesn’t decide it.',
        where: 'The comparison chart.',
      },
      {
        id: 'key',
        term: 'Key',
        simple: 'The note a song feels at home on, and whether it uses the major or the minor scale built on it.',
        exact: 'Estimated by comparing the song’s pitch profile with the typical profile of all 24 major and minor keys (Krumhansl-Schmuckler) and taking the closest.',
        where: 'The Pitch profile and Facts tabs.',
      },
      {
        id: 'key-clarity',
        term: 'Key clarity',
        simple: 'How surely a song sits in one key. A low value means its notes don’t point clearly to one.',
        exact: 'The correlation between the song’s pitch profile and its best-fitting key. 1 would be a perfect fit.',
        where: 'The comparison chart.',
      },
      {
        id: 'pitch-profile',
        term: 'Pitch profile',
        simple: 'How much of each of the 12 notes, C to B, a song uses.',
        exact: 'Average chroma: the energy of each note with every octave folded together, so a low C and a high C both count as C.',
        where: 'The Pitch profile tab of a comparison.',
      },
    ],
  },
  {
    title: 'Reading the results',
    entries: [
      {
        id: 'match',
        term: 'Match %',
        simple: 'How alike two songs are across the parts you left on. The order matters more than the number: the closest song in the catalog can still be well under 100%.',
        exact: 'A weighted average of the cosine similarities of the parts switched on: overall sound counts 8, timbre 2 and the other four 1 each, the mix that found the best matches when we tested it. Each part is measured against the catalog’s average song. A part can fall below zero; it shows as 0% but still pulls the average down.',
        where: 'Every result on the search page.',
      },
      {
        id: 'of-the-catalog',
        term: '“Than 80% of the catalog”',
        simple: 'Where a song stands among all the songs Segue knows. “Faster than 80%” means 8 in 10 of them are slower.',
        exact: 'A percentile, with ties counted half. It lets one chart hold BPM, hertz and decibels side by side.',
        where: 'The comparison chart, and the home page.',
      },
      {
        id: 'song-map',
        term: 'Song map',
        simple: 'Every dot is a song, and songs close together sound alike. The directions mean nothing, and distance across the map isn’t a score.',
        exact: 't-SNE squeezes all 652 numbers per song down to two. It keeps close neighbours close and gives up the long distances.',
        where: 'The home page, and the Map tab of a comparison.',
      },
    ],
  },
]
