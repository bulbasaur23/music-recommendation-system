import { useHashScroll } from '@/site/useHashScroll'
import { GLOSSARY } from './entries'

/** `/glossary`: every measure the site shows, in plain words. Static, so it reads fully while
 *  the API is asleep; each word has its own address (`/glossary#timbre`). */
export default function GlossaryPage() {
  useHashScroll()
  return (
    <main className="glossary">
      <header className="glossary-head">
        <h1 className="glossary-title">Glossary</h1>
        <p className="home-intro">The words Segue uses, each in plain language first and in musical terms second.</p>
        <nav aria-label="Words">
          <ul className="glossary-index">
            {GLOSSARY.flatMap((g) => g.entries).map((e) => (
              <li key={e.id}>
                <a href={`#${e.id}`}>{e.term}</a>
              </li>
            ))}
          </ul>
        </nav>
      </header>
      <div className="paper glossary-paper">
        {GLOSSARY.map((group, i) => (
          <section className="glossary-group" key={group.title} aria-labelledby={`group-${i}`}>
            <h2 className="home-h2" id={`group-${i}`}>
              {group.title}
            </h2>
            <div className="glossary-entries">
              {group.entries.map((e) => (
                <article className="glossary-entry" id={e.id} key={e.id}>
                  <h3 className="home-h3">{e.term}</h3>
                  <p className="glossary-simple">{e.simple}</p>
                  <p className="glossary-exact">{e.exact}</p>
                  <p className="glossary-where">
                    <span>Where you see it:</span> {e.where}
                  </p>
                </article>
              ))}
            </div>
          </section>
        ))}
      </div>
    </main>
  )
}
