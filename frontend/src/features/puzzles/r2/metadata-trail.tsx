import { useState } from 'react'
import type { FormEvent } from 'react'
import type { PuzzleProps } from '../registry'
import './round2.css'

interface ArchiveFile {
  filename: string
  modified_utc: string
  modified_by: string
  hash_before: string
  hash_after: string
  history: string | string[]
}

export interface MetadataAnswer {
  lock_time_utc: string
  suspect_file: string
  backup_file: string
  account_id: string
}

export interface MetadataFeedback { message: string }
export interface MetadataPayload {
  presentation: 'original' | 'divergent'
  timeline_utc: string[]
  files: ArchiveFile[]
  feedback: MetadataFeedback | null
}

function isFile(value: unknown): value is ArchiveFile {
  if (!value || typeof value !== 'object') return false
  return 'filename' in value && typeof value.filename === 'string' &&
    'modified_utc' in value && typeof value.modified_utc === 'string' &&
    Number.isFinite(Date.parse(value.modified_utc)) &&
    'modified_by' in value && typeof value.modified_by === 'string' &&
    'hash_before' in value && typeof value.hash_before === 'string' &&
    'hash_after' in value && typeof value.hash_after === 'string' &&
    'history' in value && (typeof value.history === 'string' ||
      (Array.isArray(value.history) && value.history.every((item: unknown) => typeof item === 'string')))
}

function isFeedback(value: unknown): value is MetadataFeedback {
  return typeof value === 'object' && value !== null &&
    'message' in value && typeof value.message === 'string'
}

function isPayload(value: unknown): value is MetadataPayload {
  if (!value || typeof value !== 'object') return false
  return 'presentation' in value && (value.presentation === 'original' || value.presentation === 'divergent') &&
    'timeline_utc' in value && Array.isArray(value.timeline_utc) &&
    value.timeline_utc.every((stamp: unknown) => typeof stamp === 'string' && Number.isFinite(Date.parse(stamp))) &&
    'files' in value && Array.isArray(value.files) && value.files.every(isFile) &&
    'feedback' in value && (value.feedback === null || isFeedback(value.feedback))
}

const utc = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit',
  minute: '2-digit', hourCycle: 'h23', timeZone: 'UTC',
})

export default function MetadataTrail({ question, progress, submit }: PuzzleProps) {
  const [lock, setLock] = useState('')
  const [suspect, setSuspect] = useState('')
  const [backup, setBackup] = useState('')
  const [account, setAccount] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const payload: unknown = question.payload
  if (!isPayload(payload)) return <p role="alert">Archive records are unavailable.</p>

  const disabled = busy || progress.status !== 'active' || payload.feedback !== null
  const ready = !!lock && !!suspect && !!backup && !!account && suspect !== backup
  const accounts = [...new Set(payload.files.map(file => file.modified_by))].sort()

  async function fileFindings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (disabled || !ready) return
    setBusy(true)
    setMessage('')
    try {
      const answer: MetadataAnswer = {
        lock_time_utc: lock, suspect_file: suspect, backup_file: backup, account_id: account,
      }
      const result = await submit({ ...answer })
      if (isFeedback(result.feedback)) setMessage(result.feedback.message)
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Submission interrupted. Try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="round-two r2-archive" data-presentation={payload.presentation} aria-label="Classified archive">
      <header className="r2-status">
        <span>{payload.presentation === 'divergent' ? 'Divergent archive mirror' : 'Original archive index'}</span>
        <span>{payload.files.length} file records</span>
      </header>
      <p>A changed hash supports further investigation. It does not establish guilt.</p>
      <details className="r2-file">
        <summary>Normalized Round 1 timeline</summary>
        <ul>{payload.timeline_utc.map((stamp, index) => (
          <li key={index}><time dateTime={stamp}>{utc.format(new Date(stamp))} UTC</time></li>
        ))}</ul>
      </details>
      <div className="r2-file-grid">
        {payload.files.map(file => (
          <details className="r2-file" key={file.filename}>
            <summary>{file.filename}</summary>
            <dl>
              <dt>Modified</dt><dd>{utc.format(new Date(file.modified_utc))} UTC</dd>
              <dt>Account</dt><dd>{file.modified_by}</dd>
              <dt>Original hash</dt><dd><code>{file.hash_before}</code></dd>
              <dt>Current hash</dt><dd><code>{file.hash_after}</code></dd>
            </dl>
            <ul>{[file.history].flat().map((entry, index) => <li key={index}>{entry}</li>)}</ul>
          </details>
        ))}
      </div>
      <form className="r2-findings" onSubmit={event => void fileFindings(event)}>
        <fieldset disabled={disabled}>
          <legend>Investigation findings</legend>
          <p>Review your findings before filing. You can submit one report.</p>
          <label>Archive lock (UTC)
            <input type="time" step="60" required value={lock} onChange={event => setLock(event.target.value)} />
          </label>
          <label>Content-changing file
            <select required value={suspect} onChange={event => setSuspect(event.target.value)}>
              <option value="">Select a file</option>
              {payload.files.map(file => <option key={file.filename} value={file.filename} disabled={file.filename === backup}>{file.filename}</option>)}
            </select>
          </label>
          <label>Unchanged backup touch
            <select required value={backup} onChange={event => setBackup(event.target.value)}>
              <option value="">Select a different file</option>
              {payload.files.map(file => <option key={file.filename} value={file.filename} disabled={file.filename === suspect}>{file.filename}</option>)}
            </select>
          </label>
          <label>Modifying account
            <select required value={account} onChange={event => setAccount(event.target.value)}>
              <option value="">Select an account</option>
              {accounts.map(id => <option key={id}>{id}</option>)}
            </select>
          </label>
        </fieldset>
        <button type="submit" className="primary" disabled={disabled || !ready}>File findings</button>
      </form>
      <p className="r2-feedback" role="status">{message || payload.feedback?.message}</p>
    </section>
  )
}
