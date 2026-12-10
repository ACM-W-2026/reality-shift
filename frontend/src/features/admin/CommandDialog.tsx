import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import type { components } from '../../types/api.generated'

type Team = components['schemas']['TeamMonitor']
type Review = components['schemas']['ReviewView']
type State = components['schemas']['OrganiserState']

export type Draft = {
  action: string
  label: string
  team?: Team
  review?: Review
}

export const titles: Record<string, string> = {
  create_teams: 'Create participants', open_event: 'Open investigation',
  rotate_access_code: 'Replace access code', freeze: 'Freeze submissions', unfreeze: 'Unfreeze submissions',
  set_visibility: 'Set leaderboard visibility', finalize: 'Finalize results',
  pause_timer: 'Pause timer', resume_timer: 'Resume timer', extend_timer: 'Extend timer',
  recover_puzzle: 'Recover current puzzle', unlock_round: 'Unlock next round', reset_team: 'Reset participant',
  revoke_session: 'Revoke session', reassign_set: 'Reassign set', approve_review: 'Approve answer',
  reject_review: 'Reject answer',
}

const notes: Record<string, string> = {
  create_teams: 'Enter one participant per line. Append | A, | B or | C to assign a set explicitly. The server balances participants without a set. Codes appear once, immediately after creation.',
  open_event: 'Allows each participant to begin independently. Their timer starts when they start the first puzzle.',
  rotate_access_code: 'Issues a new code and ends existing sessions for this participant. Their set and investigation progress are preserved.',
  freeze: 'Participant commands will be suspended. Running timers continue under the event policy.',
  finalize: 'Locks scoring and enables the final CSV. All started participants must finish and all pending reviews must be resolved.',
  reset_team: 'Clears this participant’s current progress, scores and evidence, and disconnects its session. The original access code remains valid. Review history is retained.',
  recover_puzzle: 'Applies the event’s assistance policy and releases the current puzzle’s recovery evidence.',
  unlock_round: 'Recovers unfinished puzzles in this round and records the selected narrative decision before advancing.',
  revoke_session: 'Disconnects the current participant session. The participant can sign in again with its existing code.',
}
const next: Record<string, [string, string[]]> = {
  r1: ['r2', ['original', 'divergent']],
  r2: ['r3', ['isolate', 'retain']],
  r3: ['r4', ['source', 'content']],
}

function parameters(draft: Draft, values: FormData): Record<string, unknown> {
  switch (draft.action) {
    case 'create_teams': {
      const lines = String(values.get('teams')).split('\n').map(line => line.trim()).filter(Boolean)
      if (lines.length < 1 || lines.length > 100) throw new Error('Enter between 1 and 100 participant names.')
      return { teams: lines.map(line => {
        const parts = line.split('|').map(part => part.trim())
        const [display_name, set] = parts
        if (parts.length > 2 || !display_name || display_name.length > 100 || (set && !['A', 'B', 'C'].includes(set))) {
          throw new Error('Use a participant name of up to 100 characters and an optional | A, | B or | C.')
        }
        return { display_name, set_id: set || null }
      }) }
    }
    case 'set_visibility': return { visibility: values.get('visibility') }
    case 'reassign_set': return { set_id: values.get('set_id') }
    case 'extend_timer': return { extension_seconds: Number(values.get('extension')) }
    case 'unlock_round': return { round_id: next[draft.team!.round_id!][0], choice: values.get('choice') }
    case 'approve_review': return { review_id: draft.review!.id, tier: values.get('tier') }
    case 'reject_review': return { review_id: draft.review!.id }
    default: return {}
  }
}

export function CommandDialog({ draft, state, close, run }: {
  draft: Draft; state: State; close: () => void
  run: (draft: Draft, reason: string, parameters: Record<string, unknown>) => Promise<void>
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { dialog.current?.showModal() }, [])
  const { action, team, review } = draft
  const title = titles[action]
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      const values = new FormData(event.currentTarget)
      const reason = String(values.get('reason')).trim()
      if (!reason) throw new Error('Enter an audit reason.')
      await run(draft, reason, parameters(draft, values))
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Command failed.')
    } finally {
      setBusy(false)
    }
  }
  return <dialog ref={dialog} aria-labelledby="ops-command-title" className="ops-dialog"
    onCancel={event => { event.preventDefault(); if (!busy) close() }}>
    <form className="ops-form" onSubmit={event => void submit(event)}>
      <h2 id="ops-command-title">{title}</h2>
      {team && <p>{team.display_name} · Set {team.set_id}</p>}
      {notes[action] && <p>{notes[action]}</p>}
      {action === 'create_teams' && <label>Participant names<textarea required rows={6} name="teams" placeholder={'Alex | C\nSam'}/></label>}
      {action === 'set_visibility' && <label>Visibility<select name="visibility" defaultValue={state.visibility}>
        <option value="hidden">Hidden</option><option value="visible">Visible during gameplay</option>
        <option value="final_only">Visible after finalization</option>
      </select></label>}
      {action === 'reassign_set' && <label>New set<select name="set_id" defaultValue={team?.set_id === 'A' ? 'B' : 'A'}>{['A', 'B', 'C'].filter(set => set !== team?.set_id).map(set => <option key={set}>{set}</option>)}</select></label>}
      {action === 'extend_timer' && <label>Additional seconds<input type="number" name="extension" min={1} max={86400} required defaultValue={60}/></label>}
      {action === 'unlock_round' && team?.round_id && <label>Decision for {team.round_id.toUpperCase()}<select name="choice" required defaultValue="">
        <option value="" disabled>Select a decision</option>
        {next[team.round_id][1].map(choice => <option key={choice}>{choice}</option>)}
      </select></label>}
      {action === 'approve_review' && review && <label>Rarity tier<select name="tier" required defaultValue="">
        <option value="" disabled>Select an evaluator tier</option>
        {Object.entries(review.tiers).map(([key, tier]) => <option value={key} key={key}>{key} · {tier.points} points · depth +{tier.depth}</option>)}
      </select></label>}
      <label>Audit reason<textarea name="reason" rows={2} required maxLength={500}/></label>
      <label className="ops-check"><input type="checkbox" required/> I confirm this action.</label>
      {error && <p role="alert" className="ops-error">{error}</p>}
      <div className="ops-actions"><button type="button" onClick={close} disabled={busy}>Cancel</button>
        <button className={action === 'reset_team' || action === 'finalize' ? 'ops-danger' : 'ops-primary'} disabled={busy}>{busy ? 'Applying…' : title}</button></div>
    </form>
  </dialog>
}
