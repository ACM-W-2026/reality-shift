import { useState, type FormEvent } from 'react'
import type { PuzzleProps } from '../registry'
import '../r4/round4.css'

type Records = {
  assets: { id: string; description: string; examination: string }[]
  provenance: { id: string; asset_id: string; filename: string; account: string; current_hash: string; modified_utc: string }[]
  trace: { node: string; time: string; event: string }[]
  archive: { file_id?: string; account_id?: string; current_hash?: string }
  selected_asset?: string
  components: string[]
  manipulation_options: Record<string, string>
  observation_options: Record<string, string>
  previous?: { message: string; credit: number }
}

export default function DigitalEvidence({ question, progress, submit }: PuzzleProps) {
  const records = question.payload as unknown as Records
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const step = question.step_id
  const selected = records.assets.find(asset => asset.id === records.selected_asset)
  const options = (values: string[]) => Object.fromEntries(values.map(value => [value, value]))
  function choice(name: string, label: string, choices: Record<string, string>) {
    return <label>{label}
      <select name={name} required defaultValue="">
        <option value="">Choose</option>
        {Object.entries(choices).map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
    </label>
  }
  async function file(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || progress.status !== 'active') return
    const values = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try {
      await submit(values)
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Submission interrupted. Try again.')
    } finally {
      setBusy(false)
    }
  }
  return <section className="r4-network" aria-label="Digital evidence investigation">
    <h2>Digital evidence investigation</h2>
    {records.previous && <p role="status">{records.previous.message} {records.previous.credit} points earned.</p>}
    <form onSubmit={event => void file(event)}>
      <fieldset disabled={busy || progress.status !== 'active'}>
        <legend>{{ 'digital-asset': 'Identify the altered asset', 'digital-findings': 'Interpret the examination', 'digital-provenance': 'Verify provenance', 'digital-origin': 'Recover the breach origin' }[step]}</legend>
        {(step === 'digital-asset' || step === 'digital-findings') && <ul className="digital-records">
          {records.assets.map(asset => <li key={asset.id}>
            <strong>{asset.id}</strong> {asset.description}<p>{asset.examination}</p>
          </li>)}
        </ul>}
        {step === 'digital-asset' && choice('asset_id', 'Which asset shows a local alteration?', options(records.assets.map(asset => asset.id)))}
        {step === 'digital-findings' && <>
          {selected && <p>Asset you selected: {selected.id}. Use the examination records to check your interpretation.</p>}
          {choice('manipulation', 'Likely modification', records.manipulation_options)}
          {choice('component', 'Duplicated component', options(records.components))}
          {choice('observation', 'Supporting observation', records.observation_options)}
        </>}
        {step === 'digital-provenance' && <>
          <p>Compare the records with the file, account, and current game hash from Round 2.</p>
          {records.archive.file_id && <p>Recovered archive record: {records.archive.file_id} · {records.archive.account_id} · {records.archive.current_hash}</p>}
          <ul className="digital-records">
            {records.provenance.map(record => <li key={record.id}>
              <strong>{record.id} · {record.asset_id}</strong>
              <p>{record.filename} · {record.account}</p>
              <p>Current game hash {record.current_hash} · {record.modified_utc}</p>
            </li>)}
          </ul>
          {choice('filename', 'Source filename', options(records.provenance.map(record => record.filename)))}
          {choice('account', 'Modifying account', options(records.provenance.map(record => record.account)))}
          {choice('current_hash', 'Current game hash fragment', options(records.provenance.map(record => record.current_hash)))}
        </>}
        {step === 'digital-origin' && <>
          <p>Which node logged the initial session, before the access was forwarded?</p>
          <ul className="digital-records">
            {records.trace.map(record => <li key={record.time}>
              <strong>{record.time} · Node {record.node}</strong> {record.event}
            </li>)}
          </ul>
          {choice('node', 'Breach origin', options(records.trace.map(record => record.node)))}
        </>}
      </fieldset>
      <button className="primary" disabled={busy || progress.status !== 'active'}>{busy ? 'Filing…' : 'File response'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
  </section>
}
