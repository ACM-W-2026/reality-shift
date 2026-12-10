import { lazy, Suspense, useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Typewriter } from '../components/cinematic/Upgrade'
import { Scene } from '../components/cinematic/Scene'
import { request } from '../features/game/commands'
import { ApiError } from '../services/api'
import type { components } from '../types/api.generated'

type Session = components['schemas']['Session']
const Investigation = lazy(() => import('./Investigation'))
const HeroRiftShader = lazy(() =>
  import('../components/cinematic/HeroRiftShader').then(m => ({ default: m.HeroRiftShader })),
)
const HeroEnsemble = lazy(() =>
  import('../components/cinematic/HeroEnsemble').then(m => ({ default: m.HeroEnsemble })),
)
export default function Experience() {
  const [session, setSession] = useState<Session | null>(null)
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const leave = useCallback((message = '') => {
    setSession(null)
    setError(message)
  }, [])

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError('')
    try {
      setSession(await request<Session>('/api/v1/auth/team', '', { code: code.trim() }))
      setCode('')
    } catch (error) {
      setError(error instanceof ApiError && error.status === 401
        ? 'Access denied. Verify your team code.'
        : 'Authentication unavailable. Try again.')
    } finally {
      setBusy(false)
    }
  }

  if (session) {
    return (
      <Suspense fallback={<main className="p-8">Opening secure channel…</main>}>
        <Investigation session={session} leave={leave} />
      </Suspense>
    )
  }

  return (
    <Scene theme="hero">
      <Suspense fallback={null}>
        <HeroRiftShader surge={busy} />
        <HeroEnsemble />
      </Suspense>
      <div className="hero">
        <div className="hero-badge-row">
          <span className="hero-badge-red">PROJECT MIRROR</span>
          <span className="hero-badge-doom">DOOMSDAY PROTOCOL</span>
        </div>
        <p className="eyebrow">SSN ACM-W PRESENTS</p>
        <h1 className="wordmark">
          <span>REALITY</span> <span>SHIFT</span>
        </h1>
        <p className="subtitle">THE CONVERGENCE</p>
        <p className="eyebrow hero-alert-line">
          <Typewriter text="THE TIMELINE HAS BEEN COMPROMISED." />
        </p>
        <p className="tagline">Two realities. One convergence. Four rounds to decide their fate.</p>
        <form className="login" onSubmit={submit}>
          <label htmlFor="team-code">Investigator access code</label>
          <input
            id="team-code"
            value={code}
            onChange={e => setCode(e.target.value)}
            placeholder="Enter access code"
            minLength={10}
            maxLength={128}
            required
            autoComplete="off"
            type="password"
          />
          <button className="primary" disabled={busy}>
            {busy ? 'Establishing connection…' : 'Enter the timeline →'}
          </button>
          <p role="alert">{error}</p>
        </form>
        <p className="eyebrow">EARTH-199999 × EARTH-838 // CLEARANCE GATE</p>
        {import.meta.env.DEV && (
          <div className="dev-links">
            <Link to="/preview">Design preview (synthetic)</Link>
            <Link to="/dev">Connectivity</Link>
          </div>
        )}
      </div>
    </Scene>
  )
}
