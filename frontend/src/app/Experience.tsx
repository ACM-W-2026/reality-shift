import { lazy, Suspense, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Typewriter } from '../components/cinematic/Upgrade'
import { Scene } from '../components/cinematic/Scene'
import { login, state, request } from '../features/game/live'
import type { TeamState } from '../features/game/live'
import { rounds, decisions } from '../features/game/catalog'
import { apiFetch, ApiError } from '../services/api'
import { readSse } from '../services/sse'

const HeroRiftShader = lazy(() =>
  import('../components/cinematic/HeroRiftShader').then(m => ({ default: m.HeroRiftShader })),
)
const HeroEnsemble = lazy(() =>
  import('../components/cinematic/HeroEnsemble').then(m => ({ default: m.HeroEnsemble })),
)
const Workspace = lazy(() =>
  import('../features/game/Workspace').then(m => ({ default: m.Workspace })),
)
const Briefing = lazy(() =>
  import('../features/game/Workspace').then(m => ({ default: m.Briefing })),
)
const Results = lazy(() =>
  import('../features/game/Workspace').then(m => ({ default: m.Results })),
)
const RoundIntro = lazy(() =>
  import('../features/game/Workspace').then(m => ({ default: m.RoundIntro })),
)

export default function Experience() {
  const [seen, setSeen] = useState<string[]>([])
  const [code, setCode] = useState('')
  const [token, setToken] = useState('')
  const [game, setGame] = useState<TeamState | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [connection, setConnection] = useState('Connecting')
  const [feedback, setFeedback] = useState('')
  const accept = (next: TeamState) => setGame(old => (!old || next.revision >= old.revision ? next : old))

  useEffect(() => {
    if (!token) return
    const controller = new AbortController()
    let retry: ReturnType<typeof setTimeout>
    let active = true
    const revoke = () => {
      setToken('')
      setGame(null)
      setError('Session ended. Enter your team code again.')
    }
    async function connect() {
      try {
        const next = await state(token, controller.signal)
        if (!active) return
        setGame(old => (!old || next.revision >= old.revision ? next : old))
        const res = await apiFetch('/api/v1/stream/team', { signal: controller.signal }, token)
        if (res.status === 401) {
          revoke()
          return
        }
        setConnection('Connected')
        for await (const msg of readSse(res)) {
          if (!active) return
          if (msg.event === 'session_revoked') {
            revoke()
            return
          }
          const latest = await state(token, controller.signal)
          if (active) setGame(old => (!old || latest.revision >= old.revision ? latest : old))
        }
      } catch (e) {
        if (active && e instanceof ApiError && e.status === 401) {
          revoke()
          return
        }
      }
      if (active) {
        setConnection('Reconnecting')
        retry = setTimeout(connect, 2500)
      }
    }
    void connect()
    return () => {
      active = false
      controller.abort()
      clearTimeout(retry)
    }
  }, [token])

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const session = await login(code.trim())
      const next = await state(session.access_token)
      setSeen([])
      setGame(next)
      setToken(session.access_token)
      setCode('')
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 401
          ? 'Access denied. Verify your team code.'
          : 'Authentication unavailable. This repository may only have the foundation API.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function command(path: `/${string}`, extra: Record<string, unknown> = {}) {
    if (!game || busy) return
    setBusy(true)
    setError('')
    setFeedback('')
    try {
      const result = await request<TeamState | { state: TeamState; text?: string; feedback?: unknown }>(path, token, {
        request_id: crypto.randomUUID(),
        expected_revision: game.revision,
        ...extra,
      })
      if ('state' in result) {
        accept(result.state)
        setFeedback(result.text ?? (result.feedback ? JSON.stringify(result.feedback) : ''))
      } else {
        accept(result)
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        setToken('')
        setGame(null)
        setError('Session expired. Sign in again.')
      } else {
        setError('Command not confirmed. Refreshing server state; check before retrying.')
        try {
          accept(await state(token))
        } catch {
          /* stream will retry */
        }
      }
    } finally {
      setBusy(false)
    }
  }

  if (game) {
    const round = rounds.find(r => r.id === game.round_id)
    const logout = async () => {
      try {
        const res = await apiFetch('/api/v1/auth/session', { method: 'DELETE' }, token)
        if (!res.ok && responseNot401(res)) throw Error()
        setToken('')
        setGame(null)
      } catch {
        setError('Sign-out not confirmed. Try again.')
      }
    }
    if (game.phase === 'completed') {
      return (
        <Suspense fallback={<main className="p-8">Loading investigation report…</main>}>
          <Results score={game.score.total} evidence={game.evidence.map(x => x.title)} onExit={logout} />
        </Suspense>
      )
    }
    if (!round) {
      return (
        <Suspense fallback={<main className="p-8">Loading mission briefing…</main>}>
          <Briefing
            onNext={() => {
              void state(token).then(accept).catch(() => setError('State unavailable.'))
            }}
            label="Refresh mission status"
            note={error || 'Waiting for the organiser to open the investigation.'}
          />
        </Suspense>
      )
    }
    if (!seen.includes(round.id) && !game.question && !game.pending_decision && game.round_timer?.status !== 'running') {
      return (
        <Suspense fallback={<main className="p-8">Loading round channel…</main>}>
          <RoundIntro round={round} onNext={() => setSeen(old => [...old, round.id])} />
        </Suspense>
      )
    }
    return (
      <Suspense fallback={<main className="p-8">Loading workspace…</main>}>
        <Workspace
          round={round}
          score={game.score.total}
          team={game.display_name}
          connection={connection}
          timer={game.question?.timer ?? game.round_timer}
          serverTime={game.server_time}
          evidence={game.evidence.map(x => ({ title: x.title, summary: x.summary }))}
          history={game.decisions.map(x => decisions[x.choice])}
          status={game.progress.map(p => ({ id: p.puzzle_id, status: p.status, points: p.points }))}
          error={error}
          feedback={feedback}
          busy={busy}
          onExit={logout}
        >
          {game.pending_decision ? (
            <div className="decision">
              <h2>Butterfly decision</h2>
              {game.pending_decision.choices.map(choice => (
                <button
                  key={choice}
                  disabled={busy}
                  onClick={() => void command('/api/v1/decisions', { round_id: game.pending_decision?.round_id, choice })}
                >
                  {decisions[choice]}
                </button>
              ))}
            </div>
          ) : game.question ? (
            <section>
              <h2>{game.question.puzzle_id}</h2>
              <p>{game.question.instructions}</p>
              <p className="notice">Puzzle renderer pending integration with its workstream. No generic answer submission is enabled.</p>
              {game.progress.find(p => p.puzzle_id === game.question?.puzzle_id)?.hint_available && (
                <button disabled={busy} onClick={() => void command(`/api/v1/puzzles/${game.question?.puzzle_id}/hints`)}>
                  Request hint
                </button>
              )}
              {game.progress.find(p => p.puzzle_id === game.question?.puzzle_id)?.assistance_available && (
                <button
                  disabled={busy}
                  onClick={() => {
                    if (confirm('Request terminal assistance? This may affect your score.'))
                      void command(`/api/v1/puzzles/${game.question?.puzzle_id}/assistance`)
                  }}
                >
                  Request assistance
                </button>
              )}
            </section>
          ) : (
            <section>
              <h2>Mission workspace</h2>
              {game.progress
                .filter(p => p.status === 'available' && round.puzzles.some(x => x[0] === p.puzzle_id))
                .map(p => (
                  <button key={p.puzzle_id} disabled={busy} onClick={() => void command(`/api/v1/puzzles/${p.puzzle_id}/start`)}>
                    Start {p.puzzle_id}
                  </button>
                ))}
            </section>
          )}
        </Workspace>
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

function responseNot401(res: Response) {
  return !res.ok && res.status !== 401
}
