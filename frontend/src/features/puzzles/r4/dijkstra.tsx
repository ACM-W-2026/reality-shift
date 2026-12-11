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
  const initializing = data.step === 'initialize'
  const relaxing = data.step.startsWith('relaxation-')
  const settling = data.step.startsWith('settle-')
  const final = data.step === 'final-route'
  const distanceInput = (n: string) => distances[n] ?? (data.distances?.[n]?.toString() ?? '')
  const predecessorInput = (n: string) => predecessors[n] ?? data.predecessors?.[n] ?? ''
  const table = () => ({
    distances: Object.fromEntries(data.nodes.map(n => [n, distanceInput(n) === '' ? null : Number(distanceInput(n))])),
    predecessors: Object.fromEntries(data.nodes.map(n => [n, predecessorInput(n) || null])),
  })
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
  const title = initializing ? 'Initialize distances' : relaxing ? 'Update neighbouring nodes' : settling ? 'Settle the next node' : 'File the shortest route'
  return <section className="r4-network" aria-label="Dijkstra calculation">
    <header><h2>Dijkstra step-through</h2><p>Source {data.source} · Destination {data.destination} · Mistakes {data.mistakes}/3</p></header>
    <details className="r4-card" open={initializing}>
      <summary>Restored network · {data.edges.length} weighted connections</summary>
      <ul className="r4-graph">{data.edges.map(e => <li key={`${e.from}-${e.to}`}><span>{e.from} ↔ {e.to}</span><strong>{e.weight}</strong></li>)}</ul>
    </details>
    {data.settled && <p>Settled nodes: {data.settled.join(' → ') || 'None'}</p>}
    <form onSubmit={event => void send(event)}>
      <fieldset data-step={data.step} disabled={busy || progress.status !== 'active'}>
        <legend>{title}</legend>
        {initializing && <p>Enter 0 for the source. Leave all other distances blank for infinity. Set all predecessors to None. A correct submission settles the source and updates its neighbours automatically.</p>}
        {settling && <p>Choose the unsettled node with the lowest current distance. Break ties alphabetically.</p>}
        {relaxing && <>
          <p>Update distances and predecessors using the candidate distances below. Keep the current distance and predecessor when the candidate is equal or longer.</p>
          <ul className="r4-graph">{data.calculations?.map(c => <li key={c.node}><span>Node {c.node} · Edge {c.weight}</span><strong>Candidate {c.candidate}</strong></li>)}</ul>
        </>}
        {final && <p>Trace the predecessors from {data.destination} back to {data.source}. Enter the route from source to destination and its total weight. Confirm every predecessor in the table.</p>}
        <table className="r4-distance-table">
          <thead><tr><th scope="col">Node</th>{!initializing && <th scope="col">Current<br />distance / predecessor</th>}
            {(initializing || relaxing) && <th scope="col">Your distance</th>}
            {!settling && <th scope="col">Your predecessor</th>}</tr></thead>
          <tbody>{data.nodes.map(n => <tr key={n}>
            <th scope="row">{n}</th>
            {!initializing && <td className="r4-current">{data.distances?.[n] ?? '∞'} <small> / {data.predecessors?.[n] ?? 'None'}</small></td>}
            {(initializing || relaxing) && <td><input type="number" min="0" max="100000" placeholder="∞" aria-label={`${n} distance, blank for infinity`} value={distanceInput(n)} onChange={e => setDistances({ ...distances, [n]: e.target.value })} /></td>}
            {!settling && <td><select aria-label={`${n} predecessor`} value={predecessorInput(n)} onChange={e => setPredecessors({ ...predecessors, [n]: e.target.value })}><option value="">None</option>{data.nodes.map(x => <option key={x}>{x}</option>)}</select></td>}
          </tr>)}</tbody>
        </table>
        {settling && <label className="r4-field">Next node <select required value={node} onChange={e => setNode(e.target.value)}><option value="">Choose</option>{data.nodes.filter(n => !data.settled?.includes(n)).map(n => <option key={n}>{n}</option>)}</select></label>}
        {final && <>
          <label className="r4-field">Route (nodes separated by spaces)<input required value={route} onChange={e => setRoute(e.target.value)} /></label>
          <label className="r4-field">Total cost<input required type="number" min="0" max="100000" value={cost} onChange={e => setCost(e.target.value)} /></label>
        </>}
      </fieldset>
      <button className="primary" disabled={busy || progress.status !== 'active'}>{title}</button>
    </form>
    <p role="status">{message}</p>
  </section>
}
