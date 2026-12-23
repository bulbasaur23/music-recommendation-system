import type { Theme } from './palettes'

// The S of the user's SEGUE logo (2026-12-23), in the logo's own coordinates. The logo's ten
// hairline spikes are four thicker ones here: at 16 px the originals blur into grey.
const S = 'M303 684H542V773H392V848L542 823V1136H303V1046H452V925L303 958Z'
const SPIKES =
  'M452 972L190 985L452 998ZM452 1010L93 1023L452 1036ZM303 1053L150 1066L303 1079ZM303 1095L225 1108L303 1121Z'

/** The tab icon in a palette's button colours (a pair `palettes.test.ts` gates for contrast). */
export function faviconSvg(theme: Theme): string {
  return (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">' +
    `<rect width="64" height="64" rx="14" fill="${theme.boxBg}"/>` +
    `<path fill="${theme.boxInk}" transform="translate(32 32) scale(.105) translate(-317.5 -910)" d="${S}${SPIKES}"/>` +
    '</svg>'
  )
}

/** Points the page's icon link at this palette's icon. `public/favicon.svg` is the default
 *  palette's, shown until the app loads. */
export function applyFavicon(theme: Theme) {
  document
    .querySelector('link[rel="icon"]')
    ?.setAttribute('href', `data:image/svg+xml,${encodeURIComponent(faviconSvg(theme))}`)
}
