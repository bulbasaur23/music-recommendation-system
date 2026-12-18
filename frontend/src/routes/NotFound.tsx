import { Link } from 'react-router'

export default function NotFound() {
  return (
    <main className="placeholder-page">
      <h1 className="section-header-title">Page not found</h1>
      <p>
        Nothing lives at this address. <Link to="/">Go to the home page</Link>.
      </p>
    </main>
  )
}
