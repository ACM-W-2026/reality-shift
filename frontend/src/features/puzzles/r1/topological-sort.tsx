import { useState } from 'react'
import type { PuzzleProps } from '../registry'
import { DependencyGraph, RecordOrder, RecordSelect } from './TimelineControls'
import type { ArchiveRecord, Edge } from './TimelineControls'
import './round1.css'

type TimelinePayload = { records: ArchiveRecord[]; clues?: string[]; edges?: Edge[] }

export default function TopologicalSort({ question, progress, submit }: PuzzleProps) {
  const { records, clues = [], edges: acceptedEdges = [] } = question.payload as TimelinePayload
  const [order, setOrder] = useState(() => records.map(record => record.record_id))
  const [times, setTimes] = useState<Record<string, string>>({})
  const [latest, setLatest] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [edges, setEdges] = useState<Edge[]>([])
  const [source, setSource] = useState('')
  const [sink, setSink] = useState('')
  const [merge, setMerge] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const step = question.step_id
  const exhausted = progress.status === 'exhausted'
  const canAddEdge = from && to && from !== to && edges.length < 6 && !edges.some(edge => edge.from === from && edge.to === to)
  const answer = step === 'timeline'
    ? { timestamps_utc: times, order, latest_timestamp_utc: times[latest] ?? '' }
    : step === 'dependencies' ? { edges, order } : { source, sink, in_degree_2_record: merge }
  const complete = step === 'timeline'
    ? latest && records.every(record => times[record.record_id]?.trim())
    : step === 'dependencies' ? edges.length === 6 : source && sink && merge

  async function send() {
    if (busy || !complete || exhausted) return
    setBusy(true)
    setMessage('')
    try {
      const result = await submit(answer)
      setMessage(String(result.feedback.message ?? 'Submission recorded.'))
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not submit this stage.')
    } finally {
      setBusy(false)
    }
  }

  return <form className="r1-puzzle r1-timeline" onSubmit={event => { event.preventDefault(); void send() }}>
    <fieldset disabled={busy || exhausted}>
      <legend>{step === 'timeline' ? '1 · Normalize timestamps' : step === 'dependencies' ? '2 · Reconstruct dependencies' : '3 · Identify graph properties'}</legend>
      {step === 'timeline' && <>
        <p>Enter ISO 8601 UTC timestamps, ending in Z or +00:00. IST is UTC+05:30. Use the written year, month and day for each record.</p>
        <div className="r1-table">
          <table>
            <thead><tr><th scope="col">Record</th><th scope="col">Logged timestamp</th><th scope="col">UTC timestamp</th></tr></thead>
            <tbody>{records.map(record => <tr key={record.record_id}>
              <th scope="row">{record.record_id} · {record.name}</th>
              <td>{record.raw_timestamp} {record.timezone}</td>
              <td><input aria-label={`UTC timestamp for ${record.record_id}`} value={times[record.record_id] ?? ''}
                placeholder="YYYY-MM-DDTHH:MMZ" autoCapitalize="off" autoComplete="off" spellCheck={false}
                maxLength={40} onChange={event => setTimes({ ...times, [record.record_id]: event.target.value })} /></td>
            </tr>)}</tbody>
          </table>
        </div>
        <RecordOrder title="Chronological order" records={records} order={order} onChange={setOrder} />
        <RecordSelect label="Latest timestamp belongs to" records={records} value={latest} onChange={setLatest} />
      </>}
      {step === 'dependencies' && <>
        <ul>{clues.map(clue => <li key={clue}>{clue}</li>)}</ul>
        <DependencyGraph records={records} edges={edges} />
        <fieldset>
          <legend>Directed edges</legend>
          <div className="r1-edge-controls">
            <RecordSelect label="From prerequisite" records={records} value={from} onChange={setFrom} />
            <RecordSelect label="To dependent" records={records} value={to} onChange={setTo} />
            <button type="button" disabled={!canAddEdge} onClick={() => setEdges([...edges, { from, to }])}>Add edge</button>
          </div>
          <p>{edges.length} of 6 edges</p>
          <ul className="r1-edges">{edges.map(edge => <li key={`${edge.from} ${edge.to}`}>
            <span>{edge.from} → {edge.to}</span>
            <button type="button" aria-label={`Remove edge from ${edge.from} to ${edge.to}`}
              onClick={() => setEdges(edges.filter(item => item !== edge))}>Remove</button>
          </li>)}</ul>
        </fieldset>
        <RecordOrder title="Dependency order" records={records} order={order} onChange={setOrder} />
      </>}
      {step === 'properties' && <>
        <DependencyGraph records={records} edges={acceptedEdges} />
        <p>Accepted edges · {acceptedEdges.map(edge => `${edge.from} → ${edge.to}`).join(', ')}</p>
        <RecordSelect label="Source (no incoming edges)" records={records} value={source} onChange={setSource} />
        <RecordSelect label="Sink (no outgoing edges)" records={records} value={sink} onChange={setSink} />
        <RecordSelect label="Record with two incoming edges" records={records} value={merge} onChange={setMerge} />
      </>}
      <button type="submit" className="primary" disabled={!complete}>Submit stage</button>
    </fieldset>
    <p className="notice" role="status">{exhausted ? 'Use emergency assistance to continue.' : message}</p>
  </form>
}
