/** What the catalog holds, in one sentence (search page and home page). */
export const SCOPE = "English-language songs from the charts of six English-speaking stores, famous artists' catalogues and songs visitors have added."

/** "Search 12,345 songs: …", or without the number while it isn't known. */
export const searchLine = (total?: number) =>
  total === undefined ? `Search ${SCOPE}` : `Search ${total.toLocaleString('en-US')} song${total === 1 ? '' : 's'}: ${SCOPE}`
