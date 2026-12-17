/** The six genre families the map colours songs by, from iTunes genre names. */
export type Family = 'pop' | 'rock' | 'hiphop' | 'country' | 'jazz' | 'reggae'

export const FAMILY_LABELS: Record<Family, string> = {
  pop: 'Pop & dance',
  rock: 'Rock & metal',
  hiphop: 'Hip-hop & R&B',
  country: 'Country & folk',
  jazz: 'Jazz, blues & classical',
  reggae: 'Reggae & dancehall',
}

const GENRES: Record<Family, string[]> = {
  pop: ['Pop', 'Dance', 'Electronic', 'House', 'Trance', 'Holiday', 'Christmas'],
  rock: ['Rock', 'Indie Rock', 'Metal', 'Hard Rock', 'Alternative', 'Folk-Rock'],
  hiphop: ['R&B/Soul', 'Hip-Hop/Rap', 'Hip-Hop', 'Rap', 'Soul', 'Christmas: R&B'],
  country: ['Country', 'Singer/Songwriter', 'Contemporary Folk', 'Bluegrass'],
  jazz: ['Jazz', 'Blues', 'Contemporary Blues', 'Classical', 'Classical Crossover', 'Soundtrack', 'Musicals'],
  reggae: ['Reggae', 'Modern Dancehall', 'Soca'],
}

const BY_GENRE = new Map(
  (Object.entries(GENRES) as [Family, string[]][]).flatMap(([family, names]) =>
    names.map((name) => [name.toLowerCase(), family] as const),
  ),
)

/** The family of an iTunes genre, or null (drawn in the theme's neutral "other" colour). */
export function familyOf(itunesGenre: string | null): Family | null {
  return itunesGenre ? (BY_GENRE.get(itunesGenre.toLowerCase()) ?? null) : null
}
