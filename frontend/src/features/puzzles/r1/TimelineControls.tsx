import { useId, useRef } from 'react'

export type ArchiveRecord = { record_id: string; name: string; raw_timestamp: string; timezone?: string }
export type Edge = { from: string; to: string }

export function RecordSelect({ label, records, value, onChange }: {
  label: string
  records: ArchiveRecord[]
  value: string
  onChange: (value: string) => void
}) {
  return <label>{label}
    <select value={value} onChange={event => onChange(event.target.value)}>
      <option value="">Select record</option>
      {records.map(record => <option key={record.record_id} value={record.record_id}>
        {record.record_id} · {record.name}
      </option>)}
    </select>
  </label>
}

export function RecordOrder({ title, records, order, onChange }: {
  title: string
  records: ArchiveRecord[]
  order: string[]
  onChange: (order: string[]) => void
}) {
  const dragged = useRef<number | null>(null)
  const names = new Map(records.map(record => [record.record_id, record.name]))

  function move(from: number, to: number) {
    if (from === to || to < 0 || to >= order.length) return
    const next = [...order]
    next.splice(to, 0, next.splice(from, 1)[0]!)
    onChange(next)
  }

  return <fieldset>
    <legend>{title}</legend>
    <p>Drag records into order or use the move buttons.</p>
    <ol className="r1-sequence">
      {order.map((id, index) => <li className="sequence-record" key={id} draggable
        onDragStart={event => { dragged.current = index; event.dataTransfer.setData('text/plain', id) }}
        onDragEnd={() => { dragged.current = null }}
        onDragOver={event => event.preventDefault()}
        onDrop={event => {
          event.preventDefault()
          if (dragged.current !== null) move(dragged.current, index)
          dragged.current = null
        }}>
        <span>{index + 1}. <strong>{id}</strong> · {names.get(id)}</span>
        <button type="button" aria-label={`Move ${id} up`} disabled={index === 0} onClick={() => move(index, index - 1)}>↑</button>
        <button type="button" aria-label={`Move ${id} down`} disabled={index === order.length - 1} onClick={() => move(index, index + 1)}>↓</button>
      </li>)}
    </ol>
  </fieldset>
}

export function DependencyGraph({ records, edges }: { records: ArchiveRecord[]; edges: Edge[] }) {
  const marker = useId()
  const points = new Map(records.map((record, index) => {
    const angle = index * Math.PI / 3 - Math.PI / 2
    return [record.record_id, { x: 160 + 96 * Math.cos(angle), y: 123 + 91 * Math.sin(angle) }]
  }))
  return <svg className="sample-graph" viewBox="0 0 320 246" role="img" aria-label="Directed graph of selected dependencies">
    <defs><marker id={marker} markerWidth="9" markerHeight="9" refX="8" refY="4.5" orient="auto">
      <path d="M0 0 L9 4.5 L0 9 Z" fill="currentColor" />
    </marker></defs>
    {edges.map(({ from, to }) => {
      const start = points.get(from)!
      const end = points.get(to)!
      const length = Math.hypot(end.x - start.x, end.y - start.y)
      const dx = (end.x - start.x) / length * 23
      const dy = (end.y - start.y) / length * 23
      return <line key={`${from} ${to}`} x1={start.x + dx} y1={start.y + dy} x2={end.x - dx} y2={end.y - dy}
        stroke="currentColor" strokeWidth="2" markerEnd={`url(#${marker})`} />
    })}
    {[...points].map(([id, { x, y }]) => <g key={id}>
      <circle cx={x} cy={y} r="20" fill="var(--panel)" stroke="currentColor" />
      <text x={x} y={y} fill="currentColor" textAnchor="middle" dominantBaseline="central">{id}</text>
    </g>)}
  </svg>
}
