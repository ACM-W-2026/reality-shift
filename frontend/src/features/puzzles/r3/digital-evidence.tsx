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

function Choice({ name, label, choices }: { name: string; label: string; choices: Record<string, string> }) {
  const [value, setValue] = useState('')
  return <div className="r4-field">
    <label htmlFor={`digital-${name}`}>{label}</label>
    <select id={`digital-${name}`} name={name} required value={value} onChange={event => setValue(event.target.value)}>
      <option value="">Choose</option>
      {Object.entries(choices).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
    </select>
    {Object.values(choices).some(text => text.length > 38) && <>
      {value && <p className="digital-selected">{choices[value]}</p>}
      <details>
        <summary>Read full options</summary>
        <ul className="r4-record-list">{Object.values(choices).map(text => <li key={text}>{text}</li>)}</ul>
      </details>
    </>}
  </div>
}

export default function DigitalEvidence({ question, progress, submit }: PuzzleProps) {
  const records = question.payload as unknown as Records
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const step = question.step_id
  const selected = records.assets.find(asset => asset.id === records.selected_asset)
  const options = (values: string[]) => Object.fromEntries(values.map(value => [value, value]))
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
  return <section className="r4-network digital-investigation" aria-label="Digital evidence investigation">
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
        {step === 'digital-asset' && <Choice name="asset_id" label="Which asset shows a local alteration?" choices={options(records.assets.map(asset => asset.id))} />}
        {step === 'digital-findings' && <>
          {selected && <p>Asset you selected: {selected.id}. Use the examination records to check your interpretation.</p>}
          <Choice name="manipulation" label="Likely modification" choices={records.manipulation_options} />
          <Choice name="component" label="Duplicated component" choices={options(records.components)} />
          <Choice name="observation" label="Supporting observation" choices={records.observation_options} />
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
          <Choice name="filename" label="Source filename" choices={options(records.provenance.map(record => record.filename))} />
          <Choice name="account" label="Modifying account" choices={options(records.provenance.map(record => record.account))} />
          <Choice name="current_hash" label="Current game hash fragment" choices={options(records.provenance.map(record => record.current_hash))} />
        </>}
        {step === 'digital-origin' && <>
          <p>Which node logged the initial session, before the access was forwarded?</p>
          <ul className="digital-records">
            {records.trace.map(record => <li key={record.time}>
              <strong>{record.time} · Node {record.node}</strong> {record.event}
            </li>)}
          </ul>
          <Choice name="node" label="Breach origin" choices={options(records.trace.map(record => record.node))} />
        </>}
      </fieldset>
      <button className="primary" disabled={busy || progress.status !== 'active'}>{busy ? 'Filing…' : 'File response'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
  </section>
}
