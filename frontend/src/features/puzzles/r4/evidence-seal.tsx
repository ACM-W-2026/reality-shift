import { useCallback, useState, type ReactNode } from 'react'
import { Dialog } from '../../../components/Workspace'
import type { FormEvent } from 'react'
import type { PuzzleProps } from '../registry'
import './round4.css'

type Card = { card_id: string; title: string; content: Record<string, unknown> }
type Payload = { presentation?: string; earned_route?: { route: string[] | null; cost: number | null }; step: string; suspects?: string[]; cards: Card[]; selected_card_ids: string[] }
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

function recordValue(value: unknown): ReactNode {
  if (value == null) return '—'
  if (Array.isArray(value)) {
    if (value.every(item => typeof item === 'string' || typeof item === 'number')) return value.join(' · ')
    return <ul className="r4-record-list">{value.map((item, index) => <li key={index}>{recordValue(item)}</li>)}</ul>
  }
  if (typeof value === 'object') return <RecordFields fields={value as Record<string, unknown>} />
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}T/.test(value)) {
    const date = new Date(value)
    if (!Number.isNaN(date.valueOf())) {
      return <time dateTime={value}>{date.toISOString().slice(0, 19).replace('T', ' ')} UTC</time>
    }
  }
  return String(value)
}

function RecordFields({ fields }: { fields: Record<string, unknown> }) {
  return <dl className="r4-record-fields">{Object.entries(fields).map(([key, value]) => <div key={key}>
    <dt>{key.replaceAll('_', ' ').replace(/^./, first => first.toUpperCase()).replace(/\butc\b/g, 'UTC')}</dt>
    <dd>{recordValue(value)}</dd>
  </div>)}</dl>
}

export default function EvidenceSeal({ question, progress, submit, evidence }: PuzzleProps) {
  const [selected, setSelected] = useState<string[]>([])
  const [culprit, setCulprit] = useState('')
  const [codeword, setCodeword] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [viewCodeword, setViewCodeword] = useState(false)
  const closeCodeword = useCallback(() => setViewCodeword(false), [])
  const codewordEntry = evidence.find(entry => entry.evidence_id === 'access-codeword')
  const payload: unknown = question.payload
  if (!isPayload(payload)) return <p role="alert">Evidence board unavailable.</p>
  const selecting = payload.step === 'evidence-selection'
  const accusing = payload.step === 'accusation'
  const sealing = payload.step === 'original-codeword'
  const ready = selecting ? selected.length === 5 : accusing ? !!culprit.trim() : !!codeword.trim()
  async function send(event: FormEvent) {
    event.preventDefault()
    if (!isPayload(payload) || busy || !ready || progress.status !== 'active') return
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
        {(selecting || accusing) && <>
          <legend>{selecting ? 'Select five evidence records' : 'Who controlled the account at the time of the modification?'}</legend>
          {selecting && <p>{selected.length} of 5 records selected</p>}
          {accusing && (payload.suspects?.length
            ? <div className="r4-options" role="group" aria-label="Suspects">
              {payload.suspects.map(name => <button type="button" key={name} aria-pressed={culprit === name}
                onClick={() => setCulprit(name)}>{name}</button>)}
            </div>
            : <label className="r4-field">Responsible individual<input required value={culprit} onChange={event => setCulprit(event.target.value)} /></label>)}
          <div className="r4-edges">{payload.cards.map(card => {
            const checked = selected.includes(card.card_id)
            return <article className="r4-card" key={card.card_id}>
              <details open={accusing && 'control_history' in card.content ? true : undefined}>
                <summary>{card.title}</summary>
                <div className="r4-record-scroll" tabIndex={0} role="region" aria-label={card.title}><RecordFields fields={card.content} /></div>
              </details>
              {selecting && <label className="r4-record-select">
                <input type="checkbox" aria-label={`Select ${card.title}`} checked={checked}
                  disabled={!checked && selected.length === 5}
                  onChange={event => setSelected(event.target.checked ? [...selected, card.card_id] : selected.filter(id => id !== card.card_id))} />
                {checked ? 'Record selected' : 'Select record'}
              </label>}
            </article>
          })}</div>
        </>}
        {sealing && <>
          <legend>Seal the investigation</legend>
          {codewordEntry && <button type="button" onClick={() => setViewCodeword(true)}>View recovered codeword</button>}
          <label className="r4-field">Original Round 1 codeword<input required autoComplete="off" value={codeword} onChange={event => setCodeword(event.target.value)} /></label>
        </>}
      </fieldset>
      <button className="primary" disabled={busy || progress.status !== 'active' || !ready}>Record finding</button>
    </form>
    {viewCodeword && codewordEntry && <Dialog title={codewordEntry.title} onClose={closeCodeword}>
      <p>{codewordEntry.summary}</p>
    </Dialog>}
    <p role="status">{message}</p>
  </section>
}
