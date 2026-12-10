import { useState } from 'react'
import type { FormEvent } from 'react'
import { apiFetch } from '../../services/api'
import type { components } from '../../types/api.generated'
import { operation } from './client'
import './operations.css'

export type Session = components['schemas']['Session']

export function Access({ board = false, onEnter }: { board?: boolean; onEnter: (session: Session) => void }) {
  const [participant, setParticipant] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      const session = participant
        ? await operation<Session>('/api/v1/auth/team', undefined, { code: String(values.get('code')).trim(), board_only: true })
        : await operation<Session>('/api/v1/auth/organiser', undefined, {
          username: String(values.get('username')).trim(), password: values.get('password'),
        })
      if (!board && session.role !== 'organiser') {
        await apiFetch('/api/v1/auth/session', { method: 'DELETE' }, session.access_token)
        throw new Error('An organiser account is required for the console.')
      }
      onEnter(session)
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Sign-in failed.')
    } finally {
      setBusy(false)
    }
  }

  return <main className="ops ops-access"><section className="ops-login">
    <div className="ops-brand"><span aria-hidden="true"/> Reality Shift</div>
    <h1>{board ? 'Leaderboard access' : 'Organiser sign-in'}</h1>
    {board && <div className="ops-actions">
      <button type="button" disabled={busy} aria-pressed={!participant} onClick={() => { setParticipant(false); setError('') }}>Organiser or projector</button>
      <button type="button" disabled={busy} aria-pressed={participant} onClick={() => { setParticipant(true); setError('') }}>Participant</button>
    </div>}
    <form key={String(participant)} onSubmit={event => void login(event)} className="ops-form">
      {participant ? <><label>Investigator access code<input autoComplete="off" name="code" type="password" required maxLength={128}/></label>
        <p>This sign-in gives access to standings only.</p></> : <>
        <label>Username<input name="username" autoComplete="username" required maxLength={128}/></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" required maxLength={256}/></label>
      </>}
      <button className="ops-primary" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      {error && <p role="alert" className="ops-error">{error}</p>}
    </form>
  </section></main>
}
