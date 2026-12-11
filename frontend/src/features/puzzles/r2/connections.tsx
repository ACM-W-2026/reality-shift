import { useState } from 'react'
import type { PuzzleProps } from '../registry'
import './round2.css'

export interface ConnectionsAnswer { tiles: string[] }
export interface ConnectionsFeedback { message: string; one_away?: boolean }
export interface ConnectionsPayload {
  tiles: string[]
  solved_groups: { title: string; tiles: string[] }[]
  mistakes_remaining: number
  feedback: ConnectionsFeedback | null
}

function strings(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item: unknown) => typeof item === 'string')
}

function isGroup(value: unknown): value is ConnectionsPayload['solved_groups'][number] {
  return typeof value === 'object' && value !== null &&
    'title' in value && typeof value.title === 'string' &&
    'tiles' in value && strings(value.tiles)
}

function isFeedback(value: unknown): value is ConnectionsFeedback {
  return typeof value === 'object' && value !== null &&
    'message' in value && typeof value.message === 'string'
}

function isPayload(value: unknown): value is ConnectionsPayload {
  if (!value || typeof value !== 'object') return false
  return 'tiles' in value && strings(value.tiles) &&
    'solved_groups' in value && Array.isArray(value.solved_groups) && value.solved_groups.every(isGroup) &&
    'mistakes_remaining' in value && typeof value.mistakes_remaining === 'number' &&
    'feedback' in value && (value.feedback === null || isFeedback(value.feedback))
}

export default function Connections({ question, progress, submit }: PuzzleProps) {
  const [selected, setSelected] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const payload: unknown = question.payload

  if (!isPayload(payload)) return <p role="alert">Sector recovery data is unavailable.</p>

  const visible = selected.filter(tile => payload.tiles.includes(tile))
  const inactive = progress.status !== 'active' || payload.mistakes_remaining === 0

  async function submitSelection() {
    if (inactive || busy || visible.length !== 4) return
    setBusy(true)
    setMessage('')
    try {
      const answer: ConnectionsAnswer = { tiles: visible }
      const result = await submit({ ...answer })
      setSelected([])
      if (isFeedback(result.feedback)) setMessage(result.feedback.message)
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Submission interrupted. Try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="round-two" aria-label="Sector recovery">
      <div className="r2-status">
        <span>{payload.solved_groups.length} / 4 sectors recovered</span>
        <span>{payload.mistakes_remaining} mistakes remaining</span>
      </div>
      {progress.hint_available && <p className="r2-hint-note">
        Hint 1 reveals a category title. Hint 2 reveals a tile. Each costs 1 point.
      </p>}
      {payload.solved_groups.map(group => (
        <article className="r2-sector" key={group.tiles[0]}>
          <h3>{group.title}</h3>
          <p>{group.tiles.join(' · ')}</p>
        </article>
      ))}
      <div className="tile-grid" role="group" aria-label="Archive tiles">
        {payload.tiles.map(tile => (
          <button key={tile} type="button" aria-pressed={visible.includes(tile)}
            disabled={inactive || busy}
            onClick={() => {
              setMessage('')
              setSelected(current => {
                const available = current.filter(item => payload.tiles.includes(item))
                if (available.includes(tile)) return available.filter(item => item !== tile)
                return available.length < 4 ? [...available, tile] : available
              })
            }}><span aria-hidden="true" className="r2-tile-check">{visible.includes(tile) ? "✓" : ""}</span>{tile}</button>
        ))}
      </div>
      <div className="r2-actions">
        <button type="button" disabled={busy || inactive || !visible.length}
          onClick={() => setSelected([])}>Clear selection</button>
        <button type="button" className="primary" disabled={busy || inactive || visible.length !== 4}
          onClick={() => void submitSelection()}>Submit group ({visible.length}/4)</button>
      </div>
      <p className="r2-feedback" role="status">{message || payload.feedback?.message}</p>
    </section>
  )
}
