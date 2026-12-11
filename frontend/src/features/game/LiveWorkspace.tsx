import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import { Dialog, PuzzleHeading, StateMessage } from '../../components/Workspace'
import { puzzleComponent } from '../puzzles/registry'
import { saveEvidence } from './commands'
import type { Submission, SubmissionResult, TeamState } from './commands'
import { decisions, rounds } from './catalog'
import { Scene } from '../../components/cinematic/Scene'
import { Results, RoundIntro, Workspace } from './Workspace'

const Rehearsal = (import.meta.env.DEV || import.meta.env.MODE === 'staging') ? lazy(() => import('../puzzles/Rehearsal')) : null
type Choice = TeamState['decisions'][number]['choice']
const perspectives: Record<Choice, string> = {
  original: 'Chronological reference index', divergent: 'Divergence reference index',
  isolate: 'Quarantine report', retain: 'Unified archive report',
  source: 'Provenance-oriented evidence map', content: 'Findings-oriented evidence map',
}
type Panel = 'hints' | 'assistance'

interface Props {
  state: TeamState
  status: string
  clockOffset: number
  onRefresh: () => void
  onStart: (id: TeamState['progress'][number]['puzzle_id']) => Promise<void>
  onDecision: (choice: Choice) => Promise<void>
  onAction: (action: Panel) => Promise<string>
  onSubmit: (answer: Submission['answer']) => Promise<SubmissionResult>
  onAsset: (id: string) => Promise<Blob>
  onLogout: () => Promise<void>
}

function OriginMarker({ blob }: { blob: Blob }) {
  const [url, setUrl] = useState('')
  useEffect(() => {
    const value = URL.createObjectURL(blob)
    setUrl(value)
    return () => URL.revokeObjectURL(value)
  }, [blob])
  return url ? <img src={url} alt="Restored breach-origin marker" width={320} /> : null
}

export default function LiveWorkspace({
  state, status, clockOffset, onRefresh, onStart, onDecision, onAction, onSubmit, onAsset, onLogout,
}: Props) {
  const [origin, setOrigin] = useState<{ id: string; blob: Blob }>()
  const [briefingReady, setBriefingReady] = useState(false)
  const [seen, setSeen] = useState<string[]>([])
  const [selection, setSelection] = useState<{ round: string; choice: Choice }>()
  const [panel, setPanel] = useState<Panel>()
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const close = useCallback(() => setPanel(undefined), [])
  const round = rounds.find(round => round.id === state.round_id)
  const question = state.question
  const progress = state.progress.find(item => item.puzzle_id === question?.puzzle_id)
  const available = state.progress.find(item => item.status === 'available')
  const decision = state.pending_decision
  const selected = selection?.round === decision?.round_id ? selection?.choice : undefined
  const perspective = state.decisions.at(-1)
  const Module = question && (Rehearsal && question.step_id === 'sum' && question.payload.rehearsal === true
    ? Rehearsal : puzzleComponent(question.puzzle_id))

  const download = async (id: string) => saveEvidence(id, await onAsset(id))
  async function run(operation: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await operation() }
    catch (error) { setError(error instanceof Error ? error.message : 'Request failed') }
    finally { setBusy(false) }
  }
  const exit = () => void run(onLogout)

  if (state.phase === 'completed') {
    return <Results score={state.score.total} evidence={state.evidence.map(record => (
        <details>
          <summary>{record.title}</summary>
          <p>{record.summary}</p>
          {record.asset_ids.map(id => (
            <button key={id} disabled={busy} onClick={() => void run(() => download(id))}>Download {id}</button>
          ))}
        </details>
      ))}
      onExit={exit}>
      {state.final_report && <>
        <p>Investigator {state.display_name} · Set {state.final_report.assigned_set}</p>
        <p>Source {state.final_report.selected_source ?? 'Unrecorded'}</p>
        <p>Route {state.final_report.route?.join(' → ') ?? 'Unrecorded'} · Cost {state.final_report.route_cost ?? 'Unrecorded'}</p>
        <p>Evidence cards selected {state.final_report.selected_card_ids?.length ?? 0}</p>
        <p>Accusation {state.final_report.accusation ?? 'Unrecorded'}</p>
        <p>Codeword {state.final_report.codeword_correct == null ? 'Unrecorded' : state.final_report.codeword_correct ? 'Verified' : 'Incorrect'}</p>
        <p>{Object.entries(state.final_report.round_points ?? {}).map(([round, points]) => `${round.toUpperCase()} ${points}`).join(' · ')}</p>
        <ul>{state.progress.map(puzzle => <li key={puzzle.puzzle_id}>{puzzle.puzzle_id} · {puzzle.status} · {puzzle.points}/{puzzle.max_points}</li>)}</ul>
        <p>Accusation outcome {state.final_report.accusation_outcome}</p>
        {state.final_report.deep_dive_depth != null && <p>Deep Dive depth {state.final_report.deep_dive_depth}</p>}
      </>}
      <p>MARVEL / {state.score.marvel} · CS / {state.score.computer_science}</p>
      {state.decisions.map(record => <p key={record.round_id}>{decisions[record.choice]}</p>)}
      <section aria-labelledby="post-investigation-feedback">
        <h2 id="post-investigation-feedback">Give feedback</h2>
        <p><a href="https://forms.gle/xyBjRdriFMnRXxrT8" target="_blank" rel="noopener noreferrer">
          Open the feedback form (opens in a new tab)
        </a></p>
      </section>
      <section aria-labelledby="website-credits">
        <h2 id="website-credits">Website credits</h2>
        <p>Aakash · Isha · Naren · Aadhithya · Hemnath · Manaswini</p>
      </section>
      <p role="alert">{error}</p>
    </Results>
  }
  if (state.phase === 'lobby' && (!briefingReady || !state.can_start)) {
    return <Scene theme="briefing">
      <div className="briefing-layout">
        <div className="transmission-art"><span>● SECURE CHANNEL / PROJECT MIRROR</span></div>
        <section className="center-panel panel">
          <p className="eyebrow">PROJECT MIRROR / SECURE CHANNEL</p>
          <h1>Investigator lobby</h1>
          <p>Investigator <strong>{state.display_name}</strong></p>
          <p>Reconstruct the archive and record your evidence across four rounds. Your first round timer begins when you start its first puzzle.</p>
          <p role="status">{status} · {state.can_start ? 'Ready to investigate' : 'Waiting for the organiser to open gameplay'}</p>
          <button className="primary" disabled={!state.can_start}
            onClick={() => setBriefingReady(true)}>Continue to mission briefing →</button>
          <div className="workspace-actions">
            <button onClick={onRefresh}>Refresh status</button>
            <button disabled={busy} onClick={exit}>Sign out</button>
          </div>
          <p role="alert">{error}</p>
        </section>
      </div>
    </Scene>
  }
  if (!round) return null
  if (!seen.includes(round.id) && !question && !state.pending_decision
    && (!state.round_timer || state.round_timer.status === 'idle') && !panel) {
    return <RoundIntro round={round} onNext={() => setSeen(previous => [...previous, round.id])} />
  }

  const wordleTimeout = round.id === 'r1' && state.progress.some(item => item.puzzle_id === 'wordle' && item.status === 'timed_out')
    ? state.evidence.find(entry => entry.evidence_id === 'access-codeword')
    : undefined
  const step = question?.timer
  const roundTimer = state.round_timer
  const useStep = !!step?.deadline_at && roundTimer?.status !== 'paused'
    && (!roundTimer?.deadline_at || Date.parse(step.deadline_at) <= Date.parse(roundTimer.deadline_at))
  return (
    <Workspace round={round} score={state.score.total} team={state.display_name}
      connection={status} timer={useStep ? step : roundTimer} clockOffset={clockOffset}
      timerLabel={useStep ? 'STEP TIME' : 'ROUND TIME'}
      evidence={state.evidence} history={state.decisions.map(record => decisions[record.choice])}
      status={state.progress.map(item => ({ id: item.puzzle_id, status: item.status, points: item.points }))}
      error={!panel ? error : undefined} busy={busy} onExit={exit}
      onDownload={id => void run(() => download(id))}>
      {wordleTimeout && <p role="status">Wordle timed out. {wordleTimeout.summary}</p>}
      {perspective && <p>{perspectives[perspective.choice]}</p>}
      {decision ? (
        <div className="decision">
          <h2>Butterfly decision</h2>
          {decision.round_id === 'r3' && state.evidence.filter(record => record.evidence_id === 'breach-origin').map(record =>
            <div key={record.evidence_id}>
              <p>{record.summary}</p>
              {record.asset_ids.map(id => <button key={id} disabled={busy}
                onClick={() => void run(async () => {
                  const blob = await onAsset(id)
                  setOrigin({ id, blob })
                })}>View breach-origin marker</button>)}
              {origin && record.asset_ids.includes(origin.id) && <OriginMarker blob={origin.blob} />}
            </div>)}

          {decision.choices.map(choice => (
            <button key={choice} disabled={busy} aria-pressed={selected === choice}
              onClick={() => setSelection({ round: decision.round_id, choice })}>
              {decisions[choice]}
            </button>
          ))}
          <button className="primary" disabled={busy || !selected}
            onClick={() => { if (selected) void run(() => onDecision(selected)) }}>
            Confirm decision
          </button>
        </div>
      ) : question ? (
        <>
          <PuzzleHeading eyebrow={`PUZZLE / ${question.puzzle_id.toUpperCase()}`}
            title={question.step_id.startsWith('digital-') ? 'Digital Evidence Investigation'
              : round.puzzles.find(([id]) => id === question.puzzle_id)?.[1] ?? question.puzzle_id}>
            {question.instructions}
          </PuzzleHeading>
          <div className="workspace-actions">
            {(progress?.hint_available || !!question.revealed_hints?.length) &&
              <button onClick={() => { setMessage(''); setError(''); setPanel('hints') }}>Hint</button>}
            {progress?.assistance_available &&
              <button onClick={() => { setMessage(''); setError(''); setPanel('assistance') }}>Assistance</button>}
          </div>
          {Module && progress ? (
            <Suspense fallback={<p>Loading puzzle…</p>}>
              <Module key={`${question.puzzle_id}:${question.step_id}`} question={question}
                progress={progress} decisions={state.decisions} evidence={state.evidence}
                submit={onSubmit} fetchAsset={onAsset} downloadAsset={download} />
            </Suspense>
          ) : <p className="notice">Puzzle workspace pending integration with its workstream.</p>}
        </>
      ) : available ? (
        <button className="primary" disabled={busy} onClick={() => void run(() => onStart(available.puzzle_id))}>
          Start puzzle
        </button>
      ) : <StateMessage title="Awaiting your next assignment">Your next investigation will appear here when it is available.</StateMessage>}
      {panel && (
        <Dialog title={panel === 'hints' ? 'Request a hint' : 'Emergency assistance protocol'} onClose={close}>
          <p>{panel === 'hints' ? 'Any hint cost is determined by the event policy.'
            : 'Assistance provides a recovery path and may affect your score.'}</p>
          {panel === 'hints' && question?.revealed_hints?.map((hint, index) => <p key={index}>{hint}</p>)}
          {message && !question?.revealed_hints?.includes(message) && <p role="status">{message}</p>}
          {error && <p role="alert">{error}</p>}
          <button className="primary"
            disabled={busy || !(panel === 'hints' ? progress?.hint_available : progress?.assistance_available)}
            onClick={() => void run(async () => setMessage(await onAction(panel)))}>
            {panel === 'hints' ? 'Request hint' : 'Request assistance'}
          </button>
        </Dialog>
      )}
    </Workspace>
  )
}
