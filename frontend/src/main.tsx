import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import App from './app/App'
import './styles/index.css'

const Admin = lazy(() => import('./features/admin/Admin'))
const Board = lazy(() => import('./features/leaderboard/Board'))
const Connectivity = import.meta.env.DEV ? lazy(() => import('./app/Connectivity')) : null
const Preview = import.meta.env.DEV ? lazy(() => import('./app/Preview')) : null
const queryClient = new QueryClient()
createRoot(document.getElementById('root')!).render(<QueryClientProvider client={queryClient}><BrowserRouter><Suspense fallback={<main className="loading">Opening secure channel…</main>}><Routes><Route path="/" element={<App />} /><Route path="/admin" element={<Admin />} /><Route path="/leaderboard" element={<Board />} />{Connectivity && <Route path="/dev" element={<Connectivity />} />}{Preview && <Route path="/preview/:screen" element={<Preview />} />}<Route path="*" element={<main className="loading"><h1>Page unavailable</h1><a href="/">Return to entry</a></main>} /></Routes></Suspense></BrowserRouter></QueryClientProvider>)
