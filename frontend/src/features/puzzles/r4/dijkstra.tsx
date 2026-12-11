import { useState } from 'react'
import type { FormEvent } from 'react'
import type { PuzzleProps } from '../registry'
import './round4.css'

type Data = { edges: { from: string; to: string; weight: number }[]; step: string; source: string; nodes: string[]; destination: string; distances?: Record<string, number | null>; predecessors?: Record<string, string | null>; settled?: string[]; calculations?: { node: string; weight: number; candidate: number }[]; mistakes: number }
function isData(value: unknown): value is Data {
  if (!value || typeof value !== 'object') return false
  const p = value as Record<string, unknown>
  return Array.isArray(p.edges) && p.edges.every((e: unknown) => { if (!e || typeof e !== 'object') return false; const x = e as Record<string, unknown>; return typeof x.from === 'string' && typeof x.to === 'string' && typeof x.weight === 'number' }) && typeof p.step === 'string' && typeof p.source === 'string' && typeof p.destination === 'string' && typeof p.mistakes === 'number' && Array.isArray(p.nodes) && p.nodes.every((n: unknown) => typeof n === 'string')
}
export default function Dijkstra({ question, progress, submit }: PuzzleProps) {
  const [distances, setDistances] = useState<Record<string, string>>({})
  const [predecessors, setPredecessors] = useState<Record<string, string>>({})
  const [node, setNode] = useState('')
  const [route, setRoute] = useState('')
  const [cost, setCost] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const data: unknown = question.payload
  if (!isData(data)) return <p role="alert">Route calculation unavailable.</p>
  const table = () => ({ distances: Object.fromEntries(data.nodes.map(n => [n, distances[n] === '' || distances[n] == null ? null : Number(distances[n])])), predecessors: Object.fromEntries(data.nodes.map(n => [n, predecessors[n] || null])) })
  async function send(event: FormEvent) {
    event.preventDefault()
    if (!isData(data) || busy) return
    let answer: Record<string, unknown>
    if (data.step === 'initialize') answer = { ...table(), settled: [] }
    else if (data.step.startsWith('settle-')) answer = { node }
    else if (data.step.startsWith('relaxation-')) answer = table()
    else answer = { route: route.toUpperCase().split(/[\s,]+/).filter(Boolean), cost: cost === '' ? null : Number(cost), predecessors: table().predecessors }
    setBusy(true)
    try {
      const result = await submit(answer)
      setMessage(typeof result.feedback?.message === 'string' ? result.feedback.message : 'Step recorded.')
    } catch (error) { setMessage(error instanceof Error ? error.message : 'Submission interrupted.') }
    finally { setBusy(false) }
  }
  const editing = data.step === 'initialize' || data.step.startsWith('relaxation-') || data.step === 'final-route'
  return <section className="r4-network" aria-label="Dijkstra calculation">
    <h2>Dijkstra step-through</h2><p>Source {data.source} · Destination {data.destination} · Mistakes {data.mistakes}/3</p>
    <p>Settle the lowest distance first; break ties alphabetically. Equal candidates keep the existing predecessor.</p>
    <details><summary>Restored network</summary><ul>{data.edges.map(e => <li key={`${e.from}-${e.to}`}>{e.from} — {e.to}: {e.weight}</li>)}</ul></details>
    {data.settled && <p>Settled: {data.settled.join(', ') || 'None'}</p>}
    {data.calculations && <ul>{data.calculations.map(c => <li key={c.node}>To {c.node}: candidate {c.candidate} (edge weight {c.weight})</li>)}</ul>}
    <form onSubmit={event => void send(event)}><fieldset disabled={busy || progress.status !== 'active'}><legend>{data.step}</legend>
      <div className="r4-distance-table" role="region" aria-label="Distances and predecessors" tabIndex={0}><table><thead><tr><th>Node</th><th>Current distance</th><th>Current predecessor</th>{editing && <><th>Your distance</th><th>Your predecessor</th></>}</tr></thead><tbody>
        {data.nodes.map(n => <tr key={n}><th scope="row">{n}</th><td>{data.distances?.[n] ?? '∞'}</td><td>{data.predecessors?.[n] ?? '—'}</td>{editing && <><td><input type="number" min="0" aria-label={`${n} distance, blank for infinity`} value={distances[n] ?? ''} onChange={e => setDistances({ ...distances, [n]: e.target.value })} /></td><td><select aria-label={`${n} predecessor`} value={predecessors[n] ?? ''} onChange={e => setPredecessors({ ...predecessors, [n]: e.target.value })}><option value="">None</option>{data.nodes.map(x => <option key={x}>{x}</option>)}</select></td></>}</tr>)}
      </tbody></table></div>
      {data.step.startsWith('settle-') && <label>Next node <select required value={node} onChange={e => setNode(e.target.value)}><option value="">Choose</option>{data.nodes.filter(n => !data.settled?.includes(n)).map(n => <option key={n}>{n}</option>)}</select></label>}
      {data.step === 'final-route' && <><label>Route (nodes separated by spaces) <input required value={route} onChange={e => setRoute(e.target.value)} /></label><label>Total cost <input required type="number" min="0" value={cost} onChange={e => setCost(e.target.value)} /></label></>}
    </fieldset><button className="primary" disabled={busy || progress.status !== 'active'}>Submit step</button></form><p role="status">{message}</p>
  </section>
}
