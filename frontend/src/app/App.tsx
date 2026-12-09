import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, apiFetch } from '../services/api'
import { fetchEvidence, request, saveEvidence } from '../features/game/commands'
import type { Mutation, Submission, SubmissionResult } from '../features/game/commands'
import { puzzleComponent } from '../features/puzzles/registry'

const Rehearsal = import.meta.env.DEV ? lazy(() => import('../features/puzzles/Rehearsal')) : null
const localTime = () => performance.timeOrigin + performance.now()
const perspectives: Record<Choice, string> = {
  original: 'Chronological reference index', divergent: 'Divergence reference index',
  isolate: 'Quarantine report', retain: 'Unified archive report',
  source: 'Provenance-oriented evidence map', content: 'Findings-oriented evidence map',
}
import { subscribeTeam } from '../features/game/stream'
import { Dialog, EvidenceCard, PuzzleHeading, StateMessage, WorkspaceSurface } from '../components/Workspace'
import type { components } from '../types/api.generated'

type TeamState = components['schemas']['TeamState']
type Choice = components['schemas']['Decision']['choice']
const rounds = [
  { name: 'The Fractured Timeline', objective: 'Reconstruct the sequence. Find where reality diverged.', code: 'TEMPORAL ANALYSIS', short: 'Timeline' },
  { name: 'The Corrupted Archive', objective: 'Trace the records. Recover what was altered.', code: 'ARCHIVE RECOVERY', short: 'Archive' },
  { name: 'The Deception Protocol', objective: 'Examine the evidence. Separate signal from deception.', code: 'FORENSIC ANALYSIS', short: 'Deception' },
  { name: 'System Restoration', objective: 'Reconstruct the breach. Bring the system back online.', code: 'SYSTEM RESTORATION', short: 'Restoration' },
]
const choiceLabels: Record<Choice, string> = { original: 'Preserve Original Timeline', divergent: 'Preserve Divergent Timeline', isolate: 'Isolate Anomalous Records', retain: 'Retain Complete Archive', source: 'Verify Source', content: 'Verify Content' }
const pretty = (id: string) => id.split('-').map(x => x[0].toUpperCase() + x.slice(1)).join(' ')
function Mark() { return <span className="mark" aria-hidden="true"><i/><i/><i/></span> }
function Brand() { return <div className="brand"><Mark/><span>PROJECT<br/><b>MIRROR</b></span></div> }
export function Landing({ onEnter }: { onEnter: (code: string) => Promise<void> }) {
  const [code, setCode] = useState(''); const [error, setError] = useState(''); const [busy, setBusy] = useState(false)
  return <main className="landing"><div className="landing-grid"/><header className="landing-header"><Brand/><div className="header-right">SSN ACM-W <span> / </span> PRESENTS</div></header><div className="landing-content"><div className="hero-copy"><div className="eyebrow"><span className="red-dot"/> AN INTERACTIVE INVESTIGATION <span className="faint"> / 01</span></div><h1>REALITY<br/><em>SHIFT</em><span className="title-period">.</span></h1><div className="subtitle"><span/> THE CONVERGENCE <span/></div><p className="hero-description">Alternate Earths are colliding. Follow the fractured timelines before the Convergence consumes them both.</p><div className="hero-note"><span>YOUR CLEARANCE AWAITS</span><b>↓</b></div></div><figure className="hero-art" role="img" aria-label="Two alternate Earths collide along a luminous fissure"><figcaption><span>PROJECT MIRROR / INCURSION RECORD</span><b>EARTHS IN COLLISION</b></figcaption></figure></div><div className="entry-strip"><div><div className="eyebrow">SECURE ACCESS / INVESTIGATOR ENTRY</div><h2>Enter the investigation<span>.</span></h2><p>Use the team code provided by your event organiser.</p></div><form onSubmit={async e => { e.preventDefault(); setBusy(true); setError(''); try { await onEnter(code) } catch (err) { setError(err instanceof Error ? err.message : 'Unable to sign in') } finally { setBusy(false) } }}><label htmlFor="team-code">TEAM ACCESS CODE</label><div className="input-row"><input id="team-code" value={code} onChange={e => setCode(e.target.value)} placeholder="Enter your code" autoComplete="off" required/><button className="primary" disabled={busy}>{busy ? 'CONNECTING…' : 'ENTER SYSTEM'} <span>↗</span></button></div>{error && <p role="alert" className="error">{error}</p>}</form></div><footer className="landing-footer"><span>SSN ACM-W STUDENT CHAPTER</span><span>UNOFFICIAL MARVEL FAN EVENT</span><span>EST. FOR THE CURIOUS</span></footer></main>
}
export function Briefing({ onContinue }: { onContinue: () => void }) { return <main className="briefing"><header className="topbar"><Brand/><span className="mono">CLASSIFIED / EYES ONLY</span></header><div className="briefing-inner"><div className="eyebrow"><span className="red-dot"/> INCOMING TRANSMISSION / 001</div><div className="briefing-number">01 <span>/ MISSION BRIEFING</span></div><h1>Two Earths.<br/><em>One incursion.</em></h1><div className="briefing-body"><p>PROJECT MIRROR tracked branches in the timeline. Now two Earths are on an incursion course, and someone has altered the records that could explain why.</p><p>You are the investigators. Follow the evidence, reconstruct the incident, and identify who caused the breach.</p><div className="rule-line"><span>01</span> Work through four rounds at your own pace.</div><div className="rule-line"><span>02</span> Recover evidence and record the choices you make.</div><div className="rule-line"><span>03</span> Use hints or request assistance when you need them.</div><button className="primary" onClick={onContinue}>BEGIN INVESTIGATION <span>↗</span></button><button className="text-button" onClick={onContinue}>Skip briefing →</button></div></div><div className="briefing-stamp">MIRROR<br/>INTERNAL<br/>DOCUMENT</div></main> }
function Timer({ state, clockOffset }: { state: TeamState; clockOffset: number }) { const [now, setNow] = useState(localTime); useEffect(() => { const id = window.setInterval(() => setNow(localTime()), 1000); return () => clearInterval(id) }, []); const round = state.round_timer; const step = state.question?.timer;
  const useStep = !!step?.deadline_at && round?.status !== 'paused' &&
    (!round?.deadline_at || Date.parse(step.deadline_at) <= Date.parse(round.deadline_at));
  const timer = useStep ? step : round; const ms = timer?.status === 'paused' ? timer.paused_remaining_ms : timer?.deadline_at ? Date.parse(timer.deadline_at) - (now + clockOffset) : null; const seconds = ms === null || ms === undefined ? null : Math.max(0, Math.floor(ms / 1000)); return <div className="timer"><span>{useStep ? 'STEP TIME' : 'ROUND TIME'} {timer?.status === 'paused' && '/ PAUSED'}</span><strong>{seconds === null ? '—:—' : `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`}</strong></div> }
interface ShellProps {
  state: TeamState
  status?: string
  clockOffset?: number
  initialPanel?: string
  onDecision?: (choice: Choice) => Promise<void>
  onAction?: (action: 'hints' | 'assistance') => Promise<string>
  onStart?: (id: TeamState['progress'][number]['puzzle_id']) => Promise<void>
  onSubmit?: (answer: Submission['answer']) => Promise<SubmissionResult>
  onAsset?: (id: string) => Promise<Blob>
  onLogout?: () => Promise<void>
}

export function Shell({ state, status = 'Preview', clockOffset = 0, onDecision, onAction, onStart, onSubmit, onAsset, onLogout, initialPanel = '' }: ShellProps) {
  const [panel, setPanel] = useState(initialPanel); const [message, setMessage] = useState(''); const [busy, setBusy] = useState(false)
  const round = Math.max(0, Number(state.round_id?.slice(1) || 1) - 1); const current = rounds[round]; const progress = state.progress.find(p => p.puzzle_id === state.question?.puzzle_id)
  const close = useCallback(() => setPanel(''), [])
  const available = state.progress.find(p => p.status === 'available')
  const perspective = state.decisions.at(-1)
  const question = state.question
  const Module = question && (Rehearsal && question.step_id === 'sum' && question.payload.rehearsal === true
    ? Rehearsal : puzzleComponent(question.puzzle_id))
  const [startError, setStartError] = useState('')
  async function action(kind: 'hints' | 'assistance') { if (!onAction) { setMessage('This is a synthetic preview. No request was sent.'); return } setBusy(true); try { setMessage(await onAction(kind)) } catch (e) { setMessage(e instanceof Error ? e.message : 'Request failed') } finally { setBusy(false) } }
  return <main className={`shell round-${round + 1}`}><header className="topbar"><Brand/><div className="top-center"><span className="status-dot"/> {status.toUpperCase()} <span className="divider">/</span> {state.display_name}</div><button className="top-action" onClick={() => setPanel('context')}>MISSION CONTEXT <span>↗</span></button></header><div className="shell-main"><div className="mission-rail"><div className="round-label"><span>ROUND {String(round + 1).padStart(2, '0')} / 04</span><b>{current.code}</b></div><div className="round-steps">{rounds.map((r, i) => <div className={i === round ? 'active' : ''} key={r.short}><span>0{i + 1}</span><i/><b>{r.short}</b></div>)}</div><Timer state={state} clockOffset={clockOffset}/></div><div className="shell-content"><div className="mission-heading"><div><div className="eyebrow"><span className="red-dot"/> ACTIVE INVESTIGATION / {current.code}</div><h1>{current.name}<span>.</span></h1><p>{current.objective}</p>{perspective && <p>{perspectives[perspective.choice]}</p>}</div><div className="case-id">CASE FILE<br/><strong>PM—0{round + 1}</strong></div></div><div className="workspace-top"><div><span className="mono">WORKSPACE / {state.question ? pretty(state.question.puzzle_id).toUpperCase() : 'AWAITING ASSIGNMENT'}</span></div><div className="workspace-actions"><button onClick={() => { setMessage(''); setPanel('hint') }}>✳ <span>HINT</span></button><button onClick={() => { setMessage(''); setPanel('assistance') }}>+ <span>ASSISTANCE</span></button></div></div><WorkspaceSurface label="Puzzle workspace">{state.phase === 'completed' ? <FinalReport state={state}/> : state.pending_decision ? <Decision state={state} onDecision={onDecision}/> : state.question ? <><PuzzleHeading eyebrow={`PUZZLE / ${state.question.puzzle_id.toUpperCase()}`} title={pretty(state.question.puzzle_id)}>{state.question.instructions}</PuzzleHeading>{Module && question && progress && onSubmit && onAsset ? <Suspense fallback={<p>Loading workspace…</p>}>
    <Module key={`${question.puzzle_id}:${question.step_id}`} question={question} progress={progress} decisions={state.decisions} evidence={state.evidence} submit={onSubmit} fetchAsset={onAsset} downloadAsset={async id => saveEvidence(id, await onAsset(id))}/>
  </Suspense> : <div className="puzzle-placeholder"><div className="placeholder-symbol"><Mark/></div><div><div className="eyebrow">INVESTIGATION MODULE</div><h3>Evidence is ready for analysis.</h3><p>The {pretty(state.question.puzzle_id)} workspace will be connected by its puzzle team.</p>{progress?.attempts_remaining != null && <span className="mono">ATTEMPTS REMAINING / {progress.attempts_remaining}</span>}</div></div>}</> : available && onStart ? <><PuzzleHeading eyebrow="NEXT ASSIGNMENT" title={pretty(available.puzzle_id)}>Start this assignment when your team is ready.</PuzzleHeading>
  <button className="primary" disabled={busy} onClick={async () => {
    setBusy(true); setStartError('')
    try { await onStart(available.puzzle_id) } catch (error) { setStartError(error instanceof Error ? error.message : 'Could not start') } finally { setBusy(false) }
  }}>Start puzzle</button>{startError && <p role="alert">{startError}</p>}</> : <StateMessage title="Awaiting your next assignment">Your next investigation will appear here when it is available.</StateMessage>}</WorkspaceSurface><div className="bottom-meta"><span>PROJECT MIRROR / INVESTIGATION SYSTEM</span><span>REVISION {String(state.revision).padStart(3, '0')} &nbsp; • &nbsp; SECURE SESSION</span></div></div><aside className="utility-rail"><button onClick={() => { setMessage(''); setPanel('evidence') }}><span>▤</span> EVIDENCE <b>{String(state.evidence.length).padStart(2, '0')}</b></button><button onClick={() => setPanel('journal')}><span>⌘</span> JOURNAL <b>↗</b></button></aside></div>{panel && <Dialog title={{ evidence: 'Recovered evidence', journal: 'Investigation journal', context: 'Your mission', hint: 'Request a hint', assistance: 'Emergency assistance protocol' }[panel] || panel} onClose={close}>
  {panel === 'evidence' && (state.evidence.length ? state.evidence.map((e, i) => <EvidenceCard key={e.evidence_id} index={`EVIDENCE / ${String(i + 1).padStart(2, '0')}`} title={e.title}>{e.summary}</EvidenceCard>) : <p>No evidence recovered yet. Records you unlock will appear here.</p>)}
  {panel === 'evidence' && onAsset && state.evidence.flatMap(e => e.asset_ids.map(id =>
    <button className="text-button" key={`${e.evidence_id}:${id}`} disabled={busy} onClick={async () => {
      setMessage(''); setBusy(true)
      try { saveEvidence(id, await onAsset(id)) } catch (error) { setMessage(error instanceof Error ? error.message : 'Asset unavailable') } finally { setBusy(false) }
    }}>Download {id}</button>))}
  {panel === 'evidence' && message && <p role="alert">{message}</p>}
  {panel === 'journal' && <><p>Your investigation history is recorded as the case unfolds.</p><Trail decisions={state.decisions}/></>}
  {panel === 'context' && <><p>PROJECT MIRROR has been compromised. Investigate the convergence, follow the evidence, and reconstruct what happened.</p><p>Your progress and decisions are recorded by the secure system. Hints and recovery may be available during an investigation.</p>{onLogout && <button className="text-button" onClick={async () => {
    try { await onLogout() } catch (error) { setMessage(error instanceof Error ? error.message : 'Could not sign out') }
  }}>Sign out</button>}{message && <p role="alert">{message}</p>}</>}
  {panel === 'hint' && state.question?.revealed_hints?.map((hint, index) => <p key={index} className="feedback">{hint}</p>)}
  {(panel === 'hint' || panel === 'assistance') && <><p>{panel === 'hint' ? 'Request the next available hint. Any cost is determined by the event policy.' : 'If you cannot continue, the assistance protocol can provide a recovery path. The system will report any score adjustment.'}</p>{message && (!state.question?.revealed_hints?.includes(message)) && <p className="feedback" role="status">{message}</p>}<button className="primary" disabled={busy || (panel === 'hint' ? !progress?.hint_available : !progress?.assistance_available)} onClick={() => void action(panel === 'hint' ? 'hints' : 'assistance')}>{busy ? 'CONTACTING SYSTEM…' : panel === 'hint' ? 'REQUEST HINT' : 'REQUEST ASSISTANCE'} <span>↗</span></button>{!(panel === 'hint' ? progress?.hint_available : progress?.assistance_available) && <p className="mono">NOT CURRENTLY AVAILABLE</p>}</>}
  </Dialog>}</main>
}
function Trail({ decisions }: { decisions: TeamState['decisions'] }) { return <div className="trail">{['Timeline', 'Archive', 'Verification'].map((x, i) => <div key={x}><span className="trail-dot"/><div><small>0{i + 1} / {x.toUpperCase()}</small><strong>{decisions[i] ? choiceLabels[decisions[i].choice] : 'Awaiting decision'}</strong></div></div>)}</div> }
function Decision({ state, onDecision }: { state: TeamState; onDecision?: (choice: Choice) => Promise<void> }) { const [error, setError] = useState(''); const [selected, setSelected] = useState<Choice | null>(null); const [busy, setBusy] = useState(false); return <><PuzzleHeading eyebrow="THE BUTTERFLY TRAIL / DECISION POINT" title="Choose which branch to follow.">Your decision shapes how the next chapter is presented. Both paths preserve the opportunity to investigate.</PuzzleHeading><div className="choice-grid">{state.pending_decision?.choices.map((choice, i) => <button className={`choice ${selected === choice ? 'selected' : ''}`} onClick={() => setSelected(choice)} key={choice}><span className="mono">OPTION 0{i + 1}</span><strong>{choiceLabels[choice]}</strong><span className="choice-arrow">↗</span></button>)}</div>{error && <p role="alert" className="error">{error}</p>}<button className="primary" disabled={!selected || busy} onClick={async () => { if (!selected || !onDecision) return; setBusy(true); try { await onDecision(selected) } catch (e) { setError(e instanceof Error ? e.message : 'Unable to record decision') } finally { setBusy(false) } }}>CONFIRM DECISION <span>↗</span></button></> }
function FinalReport({ state }: { state: TeamState }) { return <><PuzzleHeading eyebrow="CASE CLOSED / INVESTIGATION REPORT" title="The Convergence dossier.">Your investigation has reached its conclusion. This report contains the records released to your team.</PuzzleHeading><div className="report-grid"><div><div className="eyebrow">RECOVERED RECORDS / {state.evidence.length}</div>{state.evidence.map((e, i) => <EvidenceCard key={e.evidence_id} index={`EXHIBIT ${i + 1}`} title={e.title}>{e.summary}</EvidenceCard>)}</div><div><div className="eyebrow">THE BUTTERFLY TRAIL</div><Trail decisions={state.decisions}/><div className="score-line"><span>INVESTIGATION SCORE</span><b>{state.score.total}</b></div>{state.final_report && <><p>Accusation outcome {state.final_report.accusation_outcome}</p>
  {state.final_report.deep_dive_depth != null && <p>Deep Dive depth {state.final_report.deep_dive_depth}</p>}</>}<p className="mono">MARVEL / {state.score.marvel} &nbsp; CS / {state.score.computer_science}</p></div></div></> }
type Session = components['schemas']['Session']

export default function App() {
  const [session, setSession] = useState<Session | null>(null)
  const [entryMessage, setEntryMessage] = useState('')
  const leave = useCallback((message = '') => {
    setEntryMessage(message)
    setSession(null)
  }, [])

  if (session) return <Investigation session={session} leave={leave}/>
  return <>
    {entryMessage && <p className="feedback" role="status">{entryMessage}</p>}
    <Landing onEnter={async code => {
      setSession(await request<Session>('/api/v1/auth/team', '', { code: code.trim() }))
      setEntryMessage('')
    }}/>
  </>
}

function Investigation({ session, leave }: { session: Session; leave: (message?: string) => void }) {
  const [briefing, setBriefing] = useState(true)
  const [status, setStatus] = useState('Connecting')
  const [streamOffset, setStreamOffset] = useState<number>()
  const [key] = useState(() => ['team-state', crypto.randomUUID()] as const)
  const pending = useRef<{ signature: string; body: Mutation } | undefined>(undefined)
  const inFlight = useRef(false)
  const client = useQueryClient()
  const token = session.access_token
  const revoked = useCallback(() => {
    client.removeQueries({ queryKey: key })
    leave('Your session ended. Enter your team code to recover your progress.')
  }, [client, key, leave])
  const query = useQuery({
    queryKey: key,
    retry: false,
    gcTime: 0,
    structuralSharing: (before, after) => {
      const old = before as TeamState | undefined
      const next = after as TeamState
      return old && old.revision > next.revision ? old : next
    },
    queryFn: async ({ signal }) => {
      const state = await request<TeamState>('/api/v1/state', token, undefined, signal)
      return state
    },
  })

  useEffect(() => {
    if (query.error instanceof ApiError && query.error.status === 401) revoked()
  }, [query.error, revoked])
  useEffect(() => {
    const stop = subscribeTeam(token, {
      status: setStatus,
      revoked,
      connected: () => { void client.invalidateQueries({ queryKey: key }) },
      event: event => {
        setStreamOffset(Date.parse(event.server_time) - localTime())
        const current = client.getQueryData<TeamState>(key)
        const deadlines = [current?.round_timer, current?.question?.timer]
          .flatMap(timer => timer?.status === 'running' && timer.deadline_at ? [Date.parse(timer.deadline_at)] : [])
        const deadline = event.deadline_at ? Date.parse(event.deadline_at) : null
        const snapshotDeadline = deadlines.length ? Math.min(...deadlines) : null
        if (!current || (event.revision !== null && event.revision > current.revision)
          || (event.revision === current.revision && deadline !== snapshotDeadline)) {
          void client.invalidateQueries({ queryKey: key })
        }
      },
    })
    return stop
  }, [token, key, client, revoked])

  if (briefing) return <Briefing onContinue={() => setBriefing(false)}/>
  const state = query.data
  if (!state) return <main className="loading">
    {query.isPending ? 'Opening secure channel…' : <>
      <h1>Connection interrupted.</h1><p role="alert">{query.error?.message}</p>
      <button className="primary" onClick={() => void query.refetch()}>RETRY ↗</button>
      <button className="text-button" onClick={() => leave()}>Return to entry</button>
    </>}
  </main>

  async function mutate<T extends TeamState | { state: TeamState }>(path: `/${string}`, fields = {}): Promise<T> {
    if (inFlight.current) throw new Error('A command is already in progress.')
    const signature = JSON.stringify([path, fields])
    const body = pending.current?.signature === signature ? pending.current.body
      : { ...fields, request_id: crypto.randomUUID(), expected_revision: state!.revision }
    pending.current = { signature, body }
    inFlight.current = true
    try {
      const result = await request<T>(path, token, body)
      pending.current = undefined
      const next = 'state' in result ? result.state : result
      client.setQueryData(key, next)
      return result
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 401) revoked()
        if (error.status === 409) void client.invalidateQueries({ queryKey: key })
        if (error.status < 500 && ![408, 429].includes(error.status)) pending.current = undefined
      }
      throw error
    } finally {
      inFlight.current = false
    }
  }
  const question = state.question
  const clockOffset = streamOffset ?? (Date.parse(state.server_time) - query.dataUpdatedAt)
  return <Shell state={state} status={status} clockOffset={clockOffset}
    onStart={async id => { await mutate<TeamState>(`/api/v1/puzzles/${id}/start`) }}
    onDecision={async choice => {
      if (state.pending_decision) await mutate<TeamState>('/api/v1/decisions', { round_id: state.pending_decision.round_id, choice })
    }}
    onAction={async action => {
      if (!question) throw new Error('No active puzzle')
      const result = await mutate<components['schemas']['AssistanceResult']>(`/api/v1/puzzles/${question.puzzle_id}/${action}`)
      return action === 'hints' ? result.text : `${result.text} (Score change: ${result.points_delta})`
    }}
    onSubmit={async answer => {
      if (!question) throw new Error('No active puzzle')
      return mutate<SubmissionResult>(`/api/v1/puzzles/${question.puzzle_id}/submissions`, { step_id: question.step_id, answer })
    }}
    onAsset={async id => {
      try { return await fetchEvidence(id, token) }
      catch (error) {
        if (error instanceof ApiError && error.status === 401) revoked()
        throw error
      }
    }}
    onLogout={async () => {
      const response = await apiFetch('/api/v1/auth/session', { method: 'DELETE' }, token)
      if (!response.ok && response.status !== 401) throw new Error('Could not sign out. Try again.')
      client.removeQueries({ queryKey: key })
      leave()
    }}
  />
}
