import { useState } from 'react'
import type { FormEvent } from 'react'
import type { PuzzleProps } from '../registry'
import './round4.css'

type Edge = { from: string; to: string; weight: number }
type Verification = { origin_log: string; destination_log: string }
type Payload = { verification?: Verification[]; candidates: Edge[]; origin_marker: string | null; presentation: string }

function validPayload(value: unknown): value is Payload {
  if (!value || typeof value !== 'object') return false
  const data = value as Record<string, unknown>
  return Array.isArray(data.candidates) && data.candidates.length === 12 &&
    data.candidates.every((edge: unknown) => {
      if (!edge || typeof edge !== 'object') return false
      const item = edge as Record<string, unknown>
      return typeof item.from === 'string' && typeof item.to === 'string' && typeof item.weight === 'number'
    }) && (data.verification === undefined || (
      Array.isArray(data.verification) && data.verification.length === data.candidates.length &&
      data.verification.every(record => record && typeof record.origin_log === 'string' && typeof record.destination_log === 'string')
    )) && (typeof data.origin_marker === 'string' || data.origin_marker === null) && typeof data.presentation === 'string'
}

export default function AccessNetwork({ question, progress, submit }: PuzzleProps) {
  const [classifications, setClassifications] = useState<Record<number, string>>({})
  const [source, setSource] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const data: unknown = question.payload
  if (!validPayload(data)) return <p role="alert">Network records are unavailable.</p>

  async function file(event: FormEvent) {
    event.preventDefault()
    if (!validPayload(data) || busy) return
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
        <div className="r4-edges">{data.candidates.map((edge, index) => <label key={`${edge.from}-${edge.to}`}>
          <span><strong>{edge.from} — {edge.to}</strong> · Weight {edge.weight}
            {data.verification && <small>{edge.from} log: {data.verification[index].origin_log} · {edge.to} log: {data.verification[index].destination_log}</small>}</span>
          <select required aria-label={`Connection ${edge.from} to ${edge.to}`} value={classifications[index] ?? ''}
            onChange={event => setClassifications({ ...classifications, [index]: event.target.value })}>
            <option value="">Choose</option><option value="genuine">Genuine</option><option value="rejected">Reject</option>
          </select>
        </label>)}</div>
        <label>Breach origin <select required value={source} onChange={event => setSource(event.target.value)}>
          <option value="">Choose a node</option>{'ABCDEF'.split('').map(node => <option key={node}>{node}</option>)}
        </select></label>
      </fieldset>
      <button className="primary" disabled={busy || progress.status !== 'active'}>File network</button>
    </form>
    <p role="status">{message}</p>
  </section>
}
