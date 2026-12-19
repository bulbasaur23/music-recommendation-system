const FOCUSABLE = 'a[href], button:not([disabled]), [tabindex]'

/** What Tab can reach inside `root`, in order: tabindex="-1" (the unselected tab
 *  buttons) is left out, even on a link or a button. */
export function tabStops(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((el) => el.getAttribute('tabindex') !== '-1')
}
