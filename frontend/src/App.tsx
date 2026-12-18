import { Navigate, Route, Routes, useLocation } from 'react-router'
import HeroPage from '@/routes/hero/HeroPage'
import NotFound from '@/routes/NotFound'
import SearchPlaceholder from '@/routes/SearchPlaceholder'
import Settings from '@/routes/Settings'
import { SiteLayout } from '@/site/SiteLayout'

/** The app's pages. The router itself is set up by the caller (main.tsx, or a test). */
export default function App() {
  return (
    <Routes>
      <Route element={<SiteLayout />}>
        <Route path="/" element={<HeroPage />} />
        <Route path="/search" element={<SearchPlaceholder />} />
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
