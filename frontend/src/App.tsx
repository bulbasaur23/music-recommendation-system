import { Navigate, Route, Routes, useLocation } from 'react-router'
import GlossaryPage from '@/routes/glossary/GlossaryPage'
import HomePage from '@/routes/home/HomePage'
import NotFound from '@/routes/NotFound'
import SearchPage from '@/routes/search/SearchPage'
import Settings from '@/routes/Settings'
import { SiteLayout } from '@/site/SiteLayout'

/** The app's pages. The router itself is set up by the caller (main.tsx, or a test). */
export default function App() {
  return (
    <Routes>
      <Route element={<SiteLayout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/search" element={<SearchPage />} />
        <Route path="/glossary" element={<GlossaryPage />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/style" element={<StyleMoved />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}

/** The style page became part of Settings: old links still work (and keep `?theme=`). */
function StyleMoved() {
  const { search } = useLocation()
  return <Navigate to={{ pathname: '/settings', search }} replace />
}
