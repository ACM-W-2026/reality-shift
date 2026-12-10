import { useState } from 'react'
import type { PuzzleProps } from '../registry'

export default function DeepDive({ question, progress, submit }: PuzzleProps) {
  const [answer, setAnswer] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const payload = question.payload
  const previous = payload.previous
  async function send(value: string) {
    setBusy(true)
    setError('')
    try { await submit({ answer: value }) }
    catch (e) { setError(e instanceof Error ? e.message : 'Submission interrupted. Try again.') }
    finally { setBusy(false) }
  }
  return <form onSubmit={event => { event.preventDefault(); void send(answer) }}>
    <p>Question {String(payload.index)} of 4 · {String(payload.depth_label)} · {String(payload.depth)} raw depth</p>
    <meter min={0} max={60} value={Number(payload.depth)} aria-label="Raw depth" />
    <h3>{String(payload.title)}</h3>
    <p>{String(payload.scope)}</p>
    {previous !== null && typeof previous === 'object' && 'message' in previous &&
      <p role="status">{String(previous.message)} · {String('raw_credit' in previous ? previous.raw_credit : 0)} raw points</p>}
    <label>Your answer <input autoFocus value={answer} maxLength={250}
      onChange={event => setAnswer(event.target.value)} /></label>
    <button className="primary" disabled={busy || !answer.trim() || progress.status !== 'active'}>Submit answer</button>
    <button type="button" disabled={busy || progress.status !== 'active'} onClick={() => void send('')}>Skip question</button>
    {error && <p role="alert">{error}</p>}
  </form>
}
