import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router'

import { Home } from './pages/Home'

// the code editor is most of the bundle, so the home page loads without it
const Workspace = lazy(() => import('./pages/Workspace'))

export function App() {
  return (
    <Suspense fallback={null}>
      <Routes>
        <Route path="/r/:repoId" element={<Workspace />} />
        <Route path="*" element={<Home />} />
      </Routes>
    </Suspense>
  )
}
