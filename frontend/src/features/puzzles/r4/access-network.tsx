import { useState } from 'react'
import type { FormEvent } from 'react'
import type { PuzzleProps } from '../registry'
import './round4.css'

type Edge = { from: string; to: string; weight: number }
type Verification = { origin_log: string; destination_log: string }
type Classification = 'genuine' | 'rejected'
type Filing = { source: string; classifications: (Classification | null)[] }
type Payload = { last_filing?: Filing | null; verification?: Verification[]; candidates: Edge[]; origin_marker: string | null; presentation: string }

function validPayload(value: unknown): value is Payload {
  if (!value || typeof value !== 'object') return false
  const data = value as Record<string, unknown>
  return Array.isArray(data.candidates) && data.candidates.length === 12 &&
    data.candidates.every((edge: unknown) => {
      if (!edge || typeof edge !== 'object') return false
      const item = edge as Record<string, unknown>
      return typeof item.from === 'string' && typeof item.to === 'string' && typeof item.weight === 'number'
    }) && (data.last_filing === undefined || data.last_filing === null || (
      typeof data.last_filing === 'object' && 'source' in data.last_filing &&
      typeof data.last_filing.source === 'string' && 'classifications' in data.last_filing &&
      Array.isArray(data.last_filing.classifications) && data.last_filing.classifications.length === data.candidates.length &&
      data.last_filing.classifications.every(value => value === null || value === 'genuine' || value === 'rejected')
    )) && (data.verification === undefined || (
      Array.isArray(data.verification) && data.verification.length === data.candidates.length &&
      data.verification.every(record => record && typeof record.origin_log === 'string' && typeof record.destination_log === 'string')
    )) && (typeof data.origin_marker === 'string' || data.origin_marker === null) && typeof data.presentation === 'string'
}

export default function AccessNetwork({ question, progress, submit }: PuzzleProps) {
  const data: unknown = question.payload
  const prior = validPayload(data) ? data.last_filing : undefined
  const [classifications, setClassifications] = useState<Record<number, Classification>>(() =>
    Object.fromEntries(prior?.classifications.flatMap((value, index) => value ? [[index, value]] : []) ?? []))
  const [source, setSource] = useState(prior?.source ?? '')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  if (!validPayload(data)) return <p role="alert">Network records are unavailable.</p>

  const ready = Object.keys(classifications).length === data.candidates.length && !!source
  const active = progress.status === 'active'
  const remaining = progress.attempts_remaining
  const previousMessage = progress.status === 'exhausted' ? 'Request assistance to restore the network and continue.'
    : prior ? 'The last filing did not match the records. Review your selections and file once more.' : ''

  async function file(event: FormEvent) {
    event.preventDefault()
    if (!validPayload(data) || busy || !ready || !active) return
    setBusy(true)
    try {
      const result = await submit({
        genuine: data.candidates.filter((_, i) => classifications[i] === 'genuine'),
        rejected: data.candidates.filter((_, i) => classifications[i] === 'rejected'),
        source,
      })
      const feedback = result.feedback
      setMessage(typeof feedback?.message === 'string' ? feedback.message : 'Network filed.')
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Submission interrupted. Try again.')
    } finally { setBusy(false) }
  }

  return <section className="r4-network" aria-label="Access network">
    <header><h2>Access network</h2><p>Reconstruct the network and identify the breach origin.</p></header>
    {data.origin_marker && <p>Recovered breach-origin marker: <strong>{data.origin_marker}</strong></p>}
    <form onSubmit={event => void file(event)}>
      {data.verification && <p>Mark a connection genuine when both endpoints recorded the same handshake ID. Reject it when the IDs differ.</p>}
      <fieldset disabled={busy || progress.status !== 'active'}>
        <legend>Classify each weighted connection</legend>
        {remaining != null && <p>{remaining} {remaining === 1 ? 'filing' : 'filings'} remaining</p>}
        <div className="r4-edges">{data.candidates.map((edge, index) => <article className="r4-card" key={`${edge.from}-${edge.to}`}>
          <strong>{edge.from} — {edge.to} · Weight {edge.weight}</strong>
          {data.verification && <dl className="r4-handshakes">
            <div><dt>{edge.from} log</dt><dd><code>{data.verification[index].origin_log}</code></dd></div>
            <div><dt>{edge.to} log</dt><dd><code>{data.verification[index].destination_log}</code></dd></div>
          </dl>}
          <div className="r4-options" role="group" aria-label={`Connection ${edge.from} to ${edge.to}`}>
            {(['genuine', 'rejected'] as const).map(value => <button key={value} type="button"
              data-choice={value} aria-pressed={classifications[index] === value}
              onClick={() => setClassifications(current => ({ ...current, [index]: value }))}>
              {classifications[index] === value && <span aria-hidden="true">✓ </span>}
              {value === 'genuine' ? 'Genuine' : 'Reject'}
            </button>)}
          </div>
        </article>)}</div>
        <label className="r4-field">Breach origin <select required value={source} onChange={event => setSource(event.target.value)}>
          <option value="">Choose a node</option>{'ABCDEF'.split('').map(node => <option key={node}>{node}</option>)}
        </select></label>
      </fieldset>
      <button className="primary" disabled={busy || !active || !ready}>File network</button>
    </form>
    <p role="status">{message || previousMessage}</p>
  </section>
}
