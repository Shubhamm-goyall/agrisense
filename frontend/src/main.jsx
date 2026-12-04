import React, { lazy, Suspense } from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import './styles.css'
import Experience from './pages/Experience.jsx'
// the Lab and the crop diary load on demand: the first screen (the map) does not wait for their code
const Lab = lazy(() => import('./pages/Lab.jsx'))
const FieldDiary = lazy(() => import('./pages/FieldDiary.jsx'))
import { LangProvider } from './lib/i18n.jsx'
import { AuthProvider } from './lib/auth.jsx'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <LangProvider>
    <AuthProvider>
    <BrowserRouter>
      <div className="grain">
        <Suspense fallback={<div className="min-h-screen bg-ink-950" />}>
        <Routes>
          <Route path="/" element={<Experience />} />
          <Route path="/lab" element={<Lab />} />
          <Route path="/field/:id" element={<FieldDiary />} />
        </Routes>
        </Suspense>
      </div>
    </BrowserRouter>
    </AuthProvider>
    </LangProvider>
  </React.StrictMode>,
)

// Installable on phones; registered only in production builds so dev hot-reload is unaffected
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js'))
}
