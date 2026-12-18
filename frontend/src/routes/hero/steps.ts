/** The hero's three steps: the note each one shows (approved prototype copy). */
export type Step = { id: 'search' | 'analyse' | 'recommend'; label: string; title: string; text: string }

export const STEPS: Step[] = [
  {
    id: 'search',
    label: 'Search',
    title: 'Step 1 // Search',
    text: 'Type a title or artist. Songs already in the catalog come back at once; others are looked up on iTunes and analysed when you pick one, which took about 3 seconds on the development PC. You can also upload an MP3 or M4A of up to 25 MB.',
  },
  {
    id: 'analyse',
    label: 'Analyse',
    title: 'Step 2 // Analyse',
    text: 'librosa measures timbre, rhythm, harmony and dynamics, and the CLAP model scores genre and overall sound: 652 numbers per song. The audio file is deleted once they are taken.',
  },
  {
    id: 'recommend',
    label: 'Recommend',
    title: 'Step 3 // Recommend',
    text: 'The ten catalog songs whose measurements are closest, ranked, each with a score for every part of the sound, plus Apple’s 30-second preview and an Apple Music link when Apple provides them.',
  },
]

export const INTRO = { title: 'How a search works', text: 'Hover or tap Search, Analyse or Recommend below to see each step.' }
