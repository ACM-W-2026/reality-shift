import { useState } from 'react'
import type { FormEvent } from 'react'
import type { PuzzleProps } from '../registry'
import './round4.css'

type Card = { card_id: string; title: string; content: Record<string, unknown> }
type Payload = { presentation?: string; earned_route?: { route: string[] | null; cost: number | null }; step: string; cards: Card[]; selected_card_ids: string[] }
function isPayload(value: unknown): value is Payload {
  if (!value || typeof value !== 'object') return false
  const p = value as Record<string, unknown>
  return typeof p.step === 'string' && Array.isArray(p.cards) && p.cards.every((v: unknown) => {
    if (!v || typeof v !== 'object') return false
    const c = v as Record<string, unknown>
    return typeof c.card_id === 'string' && typeof c.title === 'string' && typeof c.content === 'object' && c.content !== null && !Array.isArray(c.content)
  }) &&
    Array.isArray(p.selected_card_ids) && p.selected_card_ids.every((s: unknown) => typeof s === 'string')
}

export default function EvidenceSeal({ question, progress, submit }: PuzzleProps) {
  const [selected, setSelected] = useState<string[]>([])
  const [culprit, setCulprit] = useState('')
  const [codeword, setCodeword] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const payload: unknown = question.payload
  if (!isPayload(payload)) return <p role="alert">Evidence board unavailable.</p>
  async function send(event: FormEvent) {
    event.preventDefault()
    if (!isPayload(payload) || busy) return
    const answer = payload.step === 'evidence-selection' ? { card_ids: selected } :
      payload.step === 'accusation' ? { culprit } : { codeword }
    setBusy(true)
    try {
      const result = await submit(answer)
      setMessage(typeof result.feedback?.message === 'string' ? result.feedback.message : 'Finding recorded.')
    } catch (error) { setMessage(error instanceof Error ? error.message : 'Submission interrupted.') }
    finally { setBusy(false) }
  }
  return <section className="r4-network" aria-label="Evidence board">
    <h2>{payload.presentation === 'source' ? 'Source and provenance' : 'Investigation findings'}</h2>
    {payload.earned_route?.route?.length ? <p>Recorded route {payload.earned_route.route.join(' → ')} · Cost {payload.earned_route.cost}</p> : null}<p>Inspect the records and connect the evidence before sealing your conclusion.</p>
    <form onSubmit={event => void send(event)}>
      <fieldset disabled={busy || progress.status !== 'active'}>
        {payload.step === 'evidence-selection' && <><legend>Select evidence</legend><div className="r4-edges">
          {payload.cards.map(card => <article key={card.card_id}>
            <details><summary>{card.title}</summary><dl>{Object.entries(card.content).map(([key, value]) => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{typeof value === 'string' ? value : JSON.stringify(value)}</dd></div>)}</dl></details>
            <label><input type="checkbox" checked={selected.includes(card.card_id)} onChange={event => setSelected(event.target.checked ? [...selected, card.card_id] : selected.filter(id => id !== card.card_id))} /> Select record</label>
          </article>)}
        </div></>}
        {payload.step === 'accusation' && <><legend>Accusation</legend><label>Responsible individual <input required value={culprit} onChange={event => setCulprit(event.target.value)} /></label></>}
        {payload.step === 'original-codeword' && <><legend>Seal the investigation</legend><label>Original Round 1 codeword <input required autoComplete="off" value={codeword} onChange={event => setCodeword(event.target.value)} /></label></>}
      </fieldset>
      <button className="primary" disabled={busy || progress.status !== 'active'}>Record finding</button>
    </form><p role="status">{message}</p>
  </section>
}
