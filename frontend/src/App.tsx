import { Route, Routes } from 'react-router'
import Landing from '@/routes/Landing'
import { ThemeSwitcher } from '@/theme/ThemeSwitcher'

/** The app's pages. The router itself is set up by the caller (main.tsx, or a test). */
export default function App() {
  return (
    <>
      {import.meta.env.DEV && (
        <div className="fixed right-3 bottom-3 z-50 rounded-full bg-card/90 p-1 shadow-lg">
          <ThemeSwitcher />
        </div>
      )}
      <Routes>
        <Route path="/" element={<Landing />} />
      </Routes>
    </>
  )
}
