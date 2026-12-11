import { useEffect, useRef, useState } from 'react'
import type { PointerEvent } from 'react'
import type { PuzzleProps } from '../registry'
import DigitalEvidence from './digital-evidence'
import './forensics.css'

const names = { original: 'Original', ela: 'ELA', noise_residual: 'Noise residual', fft: 'FFT' }
const classifications = {
  reference_original: 'Reference original',
  locally_manipulated: 'Locally manipulated',
  authentic_global_alternate: 'Authentic global alternate',
}
const interpretations = { false_positives: 'Can produce false positives after re-encoding',
  local_corroboration: 'Compare local inconsistencies with another reading', supporting_context: 'Frequency context only' }
const calibration = { clean: 'Clean', locally_manipulated: 'Locally manipulated', clean_reencoded: 'Clean re-encode' }
type View = keyof typeof names
type Region = [number, number, number, number]
type ImageRecord = { label: string; asset_id: string; image_id?: string; sample_id?: string;
  analysis_views: { analysis_type: View; asset_id: string }[] }

function useAsset(id: string | undefined, fetchAsset: PuzzleProps['fetchAsset']) {
  const [result, setResult] = useState<{ id: string; url?: string; failed?: boolean }>()
  const [retry, setRetry] = useState(0)
  const fetchRef = useRef(fetchAsset)
  const cache = useRef(new Map<string, Promise<string>>())
  useEffect(() => { fetchRef.current = fetchAsset }, [fetchAsset])
  useEffect(() => {
    const entries = cache.current
    return () => {
      for (const promise of entries.values()) void promise.then(URL.revokeObjectURL, () => {})
      entries.clear()
    }
  }, [])
  useEffect(() => {
    if (!id) return
    let active = true
    const entries = cache.current
    let promise = entries.get(id)
    if (!promise) {
      promise = fetchRef.current(id).then(blob => URL.createObjectURL(blob))
      entries.set(id, promise)
      void promise.catch(() => { if (entries.get(id) === promise) entries.delete(id) })
    }
    void promise.then(url => { if (active) setResult({ id, url }) },
      () => { if (active) setResult({ id, failed: true }) })
    return () => { active = false }
  }, [id, retry])
  return { result: result?.id === id ? result : undefined, retry: () => setRetry(n => n + 1) }
}

function ImageForensics({ question, progress, submit, fetchAsset }: PuzzleProps) {
  const payload = question.payload
  const stage = question.step_id
  const isCalibration = stage === 'calibration'
  const records = (Array.isArray(payload.samples) ? payload.samples : Array.isArray(payload.images) ? payload.images : []) as ImageRecord[]
  const [index, setIndex] = useState(0)
  const [view, setView] = useState<View>('original')
  const [zoom, setZoom] = useState(1)
  const [mark, setMark] = useState(false)
  const [regions, setRegions] = useState<Region[]>([])
  const [draft, setDraft] = useState<Region>()
  const anchor = useRef<{ pointer: number; x: number; y: number } | null>(null)
  const [matches, setMatches] = useState<Record<string, string>>({})
  const [readings, setReadings] = useState<string[]>([])
  const archive = (payload.archive ?? {}) as Record<string, string>
  const [calibrationReadings, setCalibrationReadings] = useState<Record<string, string>>({})
  const [credential, setCredential] = useState('')
  const [join, setJoin] = useState({ file_id: '', account_id: '', current_hash: '', modified_utc: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const selected = records[index]
  const canMark = stage === 'compare-localize' && view !== 'fft'
  const marking = canMark && mark
  const assetId = view === 'original' ? selected?.asset_id : selected?.analysis_views.find(item => item.analysis_type === view)?.asset_id
  const { result, retry } = useAsset(assetId, fetchAsset)
  const id = selected?.sample_id ?? selected?.image_id ?? ''
  const imageIds = Array.isArray(payload.image_ids) ? payload.image_ids.map(String) : []
  const previous = payload.previous as { message?: string; credit?: number } | null

  const coordinate = (event: PointerEvent<HTMLDivElement>) => {
    const r = event.currentTarget.getBoundingClientRect()
    return [Math.min(1, Math.max(0, (event.clientX - r.left) / r.width)),
      Math.min(1, Math.max(0, (event.clientY - r.top) / r.height))] as const
  }
  function region(event: PointerEvent<HTMLDivElement>): Region | undefined {
    if (!anchor.current || anchor.current.pointer !== event.pointerId) return
    const [x, y] = coordinate(event)
    const { x: startX, y: startY } = anchor.current
    const brush = 0.002
    return [Math.max(0, Math.min(x, startX) - brush), Math.max(0, Math.min(y, startY) - brush),
      Math.min(1, Math.max(x, startX) + brush), Math.min(1, Math.max(y, startY) + brush)]
  }
  async function send() {
    const answer = isCalibration ? { matches, credential, interpretations: calibrationReadings }
      : stage === 'compare-localize' ? { image_id: id, regions, readings }
      : stage === 'provenance-classification' ? { classifications: matches, ...join }
      : { restore: true }
    setBusy(true)
    setError('')
    try { await submit(answer) }
    catch (e) { setError(e instanceof Error ? e.message : 'Report could not be saved. Try again.') }
    finally { setBusy(false) }
  }
  function choices(key: string, options: Record<string, string>) {
    return <select value={matches[key] ?? ''} onChange={event => setMatches(values => ({ ...values, [key]: event.target.value }))}>
      <option value="">Choose classification</option>
      {Object.entries(options).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
    </select>
  }
  return <section aria-label="Image forensics laboratory">
    <p>{payload.presentation === 'quarantine' ? 'Quarantine report' : 'Unified archive report'}</p>
    {previous?.message && <p role="status">{previous.message} · {previous.credit} points</p>}
    {selected && <>
      <div className="forensic-tools" aria-label="Select image">
        {records.map((item, i) => <button key={item.asset_id} aria-pressed={i === index}
          onClick={() => { setIndex(i); setRegions([]); setDraft(undefined); anchor.current = null }}>{item.label}</button>)}
      </div>
      <div className="forensic-tools" aria-label="Analysis view">
        {(Object.keys(names) as View[]).map(key => <button key={key} aria-pressed={view === key} onClick={() => setView(key)}>{names[key]}</button>)}
      </div>
      <p>ELA shows compression differences, noise residual shows texture inconsistencies, and FFT shows frequency patterns. Use several readings together.</p>
      <div className="forensic-tools">
        <label>Zoom <input type="range" min={1} max={8} step={0.25} value={zoom} aria-valuetext={`${Math.round(zoom * 100)}%`} onChange={event => setZoom(Number(event.target.value))} /></label>
        {stage === 'compare-localize' && <>
          <button aria-pressed={marking} disabled={!canMark} onClick={() => setMark(!mark)}>{marking ? 'Switch to pan' : 'Mark region'}</button>
          <button disabled={regions.length === 0 && !draft} onClick={() => { setRegions([]); setDraft(undefined); anchor.current = null }}>Clear marks</button>
        </>}
        <button onClick={() => setZoom(1)}>Reset zoom</button>
      </div>
      <div className="forensic-viewport" tabIndex={0} aria-label="Scrollable evidence image">
        {result?.failed ? <p role="alert">Image unavailable. <button onClick={retry}>Retry download</button></p>
          : !result?.url ? <p role="status">Loading image…</p>
            : <div className={marking ? 'forensic-image marking' : 'forensic-image'}
              style={{ width: `${zoom * 100}%`, aspectRatio: isCalibration ? '960 / 540' : '1096 / 1882' }}
              onPointerDown={event => {
                if (!marking || regions.length >= 128 || event.button !== 0) return
                event.currentTarget.setPointerCapture(event.pointerId)
                const [x, y] = coordinate(event)
                anchor.current = { pointer: event.pointerId, x, y }
                setDraft(region(event))
              }}
              onPointerMove={event => { if (anchor.current) setDraft(region(event)) }}
              onPointerCancel={() => { anchor.current = null; setDraft(undefined) }}
              onPointerUp={event => {
                const next = region(event)
                if (next) setRegions(items => [...items, next])
                anchor.current = null
                setDraft(undefined)
              }}>
              <img src={result.url} alt={`${selected.label} · ${names[view]}`} draggable={false} />
              {view !== 'fft' && [...regions, ...(draft ? [draft] : [])].map(([x, y, x2, y2], i) =>
                <span key={i} className="forensic-mark" style={{ left: `${x * 100}%`, top: `${y * 100}%`,
                  width: `${(x2 - x) * 100}%`, height: `${(y2 - y) * 100}%` }} />)}
            </div>}
      </div>
      {isCalibration ? <>
        <label>{selected.label} {choices(id, calibration)}</label>
        {(['ela', 'noise_residual', 'fft'] as const).map(key => <label key={key}>{names[key]}
          <select value={calibrationReadings[key] ?? ''} onChange={event =>
            setCalibrationReadings(values => ({ ...values, [key]: event.target.value }))}>
            <option value="">Match the interpretation</option>
            {Object.entries(interpretations).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>)}
        <label>Archive hash fragment <input maxLength={200} value={credential} onChange={event => setCredential(event.target.value)} /></label>
      </> : <fieldset>
        <legend>Supporting readings for the selected image</legend>
        {(['ela', 'noise_residual', 'fft'] as const).map(key => <label key={key}><input type="checkbox" checked={readings.includes(key)}
          onChange={event => setReadings(items => event.target.checked ? [...items, key] : items.filter(item => item !== key))} /> {names[key]}</label>)}
      </fieldset>}
    </>}
    {stage === 'provenance-classification' && <>
      {archive.file_id && <details>
        <summary>Round 2 archive record</summary>
        <p>{archive.file_id} · {archive.account_id} · {archive.current_hash} · {archive.modified_utc}</p>
      </details>}
      {imageIds.map(key => <label key={key}>Image {key} {choices(key, classifications)}</label>)}
      {(Object.entries({ file_id: 'Archive file', account_id: 'Modifying account', current_hash: 'Current game hash fragment', modified_utc: 'Modification timestamp (UTC)' }) as [keyof typeof join, string][]).map(([key, label]) =>
        <label key={key}>{label} <input value={join[key]} maxLength={200} onChange={event => setJoin(values => ({ ...values, [key]: event.target.value }))} /></label>)}
    </>}
    <button className="primary" disabled={busy || progress.status !== 'active'}
      onClick={() => void send()}>{stage === 'restore-panel' ? 'Restore breach-origin marker' : 'File findings'}</button>
    {error && <p role="alert">{error}</p>}
  </section>
}


export default function ForensicsPuzzle(props: PuzzleProps) {
  return props.question.step_id.startsWith('digital-') ? <DigitalEvidence {...props} /> : <ImageForensics {...props} />
}
