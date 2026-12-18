import { Route, Routes } from 'react-router'
import HeroPage from '@/routes/hero/HeroPage'
import NotFound from '@/routes/NotFound'
import SearchPlaceholder from '@/routes/SearchPlaceholder'
import Style from '@/routes/Style'
import { SiteLayout } from '@/site/SiteLayout'

/** The app's pages. The router itself is set up by the caller (main.tsx, or a test). */
export default function App() {
  return (
    <Routes>
      <Route element={<SiteLayout />}>
        <Route path="/" element={<HeroPage />} />
        <Route path="/search" element={<SearchPlaceholder />} />
        <Route path="/style" element={<Style />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
