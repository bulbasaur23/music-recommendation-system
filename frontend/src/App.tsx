import { Route, Routes, useLocation } from 'react-router'
import Landing from '@/routes/Landing'
import Style from '@/routes/Style'
import { ColourSwitcher } from '@/site/ColourSwitcher'

/** The app's pages. The router itself is set up by the caller (main.tsx, or a test). */
export default function App() {
  const { pathname } = useLocation()
  return (
    <>
      {/* Until a palette is chosen: a switcher on every page in development (/style has its own) */}
      {import.meta.env.DEV && pathname !== '/style' && (
        <div className="fixed right-3 bottom-3 z-50 rounded-full bg-card/90 p-1 shadow-lg">
          <ColourSwitcher />
        </div>
      )}
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/style" element={<Style />} />
      </Routes>
    </>
  )
}
