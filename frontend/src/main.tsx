import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import './styles/index.css'

const Connectivity = import.meta.env.DEV ? lazy(() => import('./app/Connectivity')) : null
const queryClient = new QueryClient()

createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={queryClient}>
    <BrowserRouter>
      <Suspense fallback={<p>Loading…</p>}>
        <Routes>
          <Route path="/" element={
            <main className="mx-auto max-w-xl p-8">
              <h1 className="text-3xl font-semibold">Reality Shift</h1>
              {import.meta.env.DEV && <a className="underline" href="/dev">Development connectivity</a>}
            </main>
          } />
          {Connectivity && <Route path="/dev" element={<Connectivity />} />}
          <Route path="*" element={<main className="p-8"><h1>Page unavailable</h1></main>} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  </QueryClientProvider>,
)
