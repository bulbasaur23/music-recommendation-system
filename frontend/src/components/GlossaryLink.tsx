/** To the glossary from the search page and the comparison sheet. A new tab, because an
 *  uploaded song's results live only in the open page and would be lost by leaving it. */
export function GlossaryLink() {
  return (
    <a className="glossary-link" href="/glossary" target="_blank" rel="noopener">
      What do these words mean? <span>(opens in a new tab)</span>
    </a>
  )
}
