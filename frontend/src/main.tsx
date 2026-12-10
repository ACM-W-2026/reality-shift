import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import './styles/index.css'
import './components/cinematic/upgrade.css'
import './components/cinematic/polish.css'
import './components/cinematic/rounds.css'
import './components/cinematic/final-layout.css'
import './components/cinematic/finish.css'
import './components/cinematic/comic.css'
import './components/cinematic/hero.css'
import Experience from './app/Experience'

const Admin = lazy(() => import('./features/admin/Admin'))
const Board = lazy(() => import('./features/leaderboard/Board'))
const Preview = import.meta.env.DEV ? lazy(() => import('./features/game/Preview')) : null
const Connectivity = import.meta.env.DEV ? lazy(() => import('./app/Connectivity')) : null
const queryClient = new QueryClient()

createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={queryClient}>
    <BrowserRouter>
      <Suspense fallback={<p className="p-8">Loading…</p>}>
        <Routes>
          <Route path="/" element={<Experience />} />
          <Route path="/admin" element={<Admin />} />
          <Route path="/leaderboard" element={<Board />} />
          {Preview && <Route path="/preview" element={<Preview />} />}
          {Preview && <Route path="/preview/:screen" element={<Preview />} />}
          {Connectivity && <Route path="/dev" element={<Connectivity />} />}
          <Route path="*" element={<main className="p-8"><h1>Page unavailable</h1><a href="/">Return to entry</a></main>} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  </QueryClientProvider>,
)
