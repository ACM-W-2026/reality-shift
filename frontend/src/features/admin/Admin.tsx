import { useCallback, useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { apiFetch, ApiError } from '../../services/api'
import type { components } from '../../types/api.generated'
import { BoardView, elapsed } from '../leaderboard/Board'
import { Access } from './Access'
import type { Session } from './Access'
import { CommandDialog, titles } from './CommandDialog'
import type { Draft } from './CommandDialog'
import { csvCell, downloadBlob, operation, useOperationsStream } from './client'

type State = components['schemas']['OrganiserState']
type Team = components['schemas']['TeamMonitor']
type Review = components['schemas']['ReviewView']
type Result = components['schemas']['OrganiserResult']

function human(value: string) {
  return value.replace(/^ops_/, '').replace(/[-_]/g, ' ').replace(/^./, c => c.toUpperCase())
}

function time(value: string) {
  return new Date(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

function needsAttention(team: Team) {
  return team.puzzle_status === 'exhausted' || team.timer?.status === 'expired' || team.recent_failed_attempts >= 3
}

function TeamTable({ state, open, credentialsPending, exportReport }: { state: State; open: (draft: Draft) => void; credentialsPending: boolean; exportReport: (teamId: string) => void }) {
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('all')
  const [set, setSet] = useState('all')
  const [selected, select] = useState<string>()
  const ordered = state.teams.filter(team =>
    team.display_name.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()) &&
    (filter === 'all' || team.phase === filter || (filter === 'attention' && needsAttention(team))) &&
    (set === 'all' || team.set_id === set),
  ).sort((a, b) => Number(needsAttention(b)) - Number(needsAttention(a)))
  const now = Date.parse(state.server_time)
  return <section className="ops-panel" aria-labelledby="ops-team-heading">
    <div className="ops-panel-header"><div><h2 id="ops-team-heading">Participant progress</h2><p>{ordered.length} of {state.registered} participants</p></div>
      <div className="ops-filters">
        <label><span>Search participants</span><input type="search" placeholder="Participant name" value={search} onChange={event => setSearch(event.target.value)}/></label>
        <label><span>Status</span><select value={filter} onChange={event => setFilter(event.target.value)}>
          <option value="all">All participants</option><option value="attention">Needs attention</option>
          <option value="registered">Registered</option><option value="active">Active</option><option value="completed">Completed</option>
        </select></label>
        <label><span>Set</span><select value={set} onChange={event => setSet(event.target.value)}>
          <option value="all">All sets</option><option>A</option><option>B</option><option>C</option>
        </select></label>
      </div>
    </div>
    <div className="ops-table-scroll" tabIndex={0} role="region" aria-label="Participant progress table"><table>
      <thead><tr><th scope="col">Participant</th><th scope="col">Progress</th><th scope="col">Score</th>
        <th scope="col">Attempts</th><th scope="col">Hints</th><th scope="col">Assists</th><th scope="col">Timer</th>
        <th scope="col">Session</th><th scope="col">Last activity</th><th scope="col">Controls</th></tr></thead>
      <tbody>{ordered.map(team => {
        const choices = [
          !state.finalized_at && !team.assignment_locked && 'reassign_set',
          !state.finalized_at && (team.timer?.status === 'running' ? 'pause_timer' : team.timer?.status === 'paused' && 'resume_timer'),
          !state.finalized_at && team.timer && team.timer.status !== 'idle' && 'extend_timer',
          !state.finalized_at && state.opened_at && team.puzzle_id && 'recover_puzzle',
          !state.finalized_at && state.opened_at && team.round_id && team.round_id !== 'r4' && 'unlock_round',
          team.session_active && 'revoke_session',
          !credentialsPending && 'rotate_access_code',
          !state.finalized_at && 'reset_team',
        ].filter((action): action is string => typeof action === 'string')
        return <TeamRows key={team.team_id} team={team} now={now} choices={choices}
          expanded={selected === team.team_id} toggle={() => select(selected === team.team_id ? undefined : team.team_id)}
          open={open} exportReport={exportReport}/>
      })}{!ordered.length && <tr><td colSpan={10}>No matching participants.</td></tr>}</tbody>
    </table></div>
  </section>
}

function TeamRows({ team, now, choices, expanded, toggle, open, exportReport }: {
  team: Team; now: number; choices: string[]; expanded: boolean; toggle: () => void
  open: (draft: Draft) => void
  exportReport: (teamId: string) => void
}) {
  const remaining = team.timer?.deadline_at
    ? elapsed(Math.max(0, Date.parse(team.timer.deadline_at) - now))
    : team.timer?.paused_remaining_ms != null ? elapsed(team.timer.paused_remaining_ms) : ''
  return <>
    <tr>
      <th scope="row">{team.display_name}<small>Set {team.set_id}{needsAttention(team) && <span className="ops-warn"> · Needs attention</span>}</small></th>
      <td><span className="ops-pill" data-tone={team.phase}>{human(team.phase)}</span>
        {team.round_id && <small>{team.round_id.toUpperCase()} · {team.puzzle_id ? human(team.puzzle_id) : 'Decision'}{team.puzzle_status === 'exhausted' ? ' · Exhausted' : ''}</small>}</td>
      <td className="ops-score">{team.score}</td><td>{team.attempts}</td><td>{team.hints}</td><td>{team.assistance}</td>
      <td>{team.timer ? human(team.timer.status) : '—'} {remaining && <small>{remaining}</small>}</td>
      <td><span className={team.session_active ? 'ops-live-text' : 'ops-muted'}>{team.stream_connected ? 'Stream open' : team.session_active ? 'Signed in' : 'None'}</span></td>
      <td>{team.last_activity ? <time dateTime={team.last_activity}>{time(team.last_activity)}</time> : '—'}
        {team.recent_failed_attempts >= 3 && <small className="ops-warn">{team.recent_failed_attempts} failed in 5 min</small>}</td>
      <td>{choices.length ? <button aria-expanded={expanded} aria-label={`Manage ${team.display_name}`} onClick={toggle}>Manage</button> : null}{team.phase === 'completed' && <button onClick={() => exportReport(team.team_id)}>Download report</button>}</td>
    </tr>
    {expanded && choices.length > 0 && <tr><td colSpan={10} className="ops-team-actions">
      <div className="ops-actions">{choices.map(action => <button key={action} onClick={() => open({ action, label: titles[action], team })}>{titles[action]}</button>)}</div>
    </td></tr>}
  </>
}

function ReviewQueue({ token, state, open }: { token: string; state: State; open: (draft: Draft) => void }) {
  const [status, setStatus] = useState('pending')
  const [page, setPage] = useState(0)
  const query = useQuery({
    queryKey: ['operations-reviews', token, status, page], gcTime: 0, retry: false,
    queryFn: ({ signal }) => operation<Review[]>(`/api/v1/organiser/reviews?status=${status}&offset=${page * 50}`, token, undefined, signal),
  })
  return <section className="ops-panel">
    <div className="ops-panel-header"><div><h2>Deep Dive reviews</h2><p>Pending answers contribute no review credit to provisional standings.</p></div>
      <div className="ops-filters"><label><span>Review status</span><select value={status}
        onChange={event => { setStatus(event.target.value); setPage(0) }}>
        <option value="pending">Pending</option><option value="approved">Approved</option>
        <option value="rejected">Rejected</option><option value="voided">Voided by reset</option>
      </select></label></div>
    </div>
    {query.error && <p className="ops-error ops-panel-body" role="alert">{query.error.message}</p>}
    <div className="ops-panel-body ops-review-list">
      {query.isPending && <p>Loading reviews…</p>}
      {query.data?.length === 0 && <p>No reviews on this page.</p>}
      {query.data?.map(review => {
        const team = state.teams.find(row => row.team_id === review.team_id)
        return <article className="ops-review" key={review.id}>
          <div className="ops-actions"><strong>{review.display_name}</strong><span className="ops-pill">{human(review.status)}</span>
            <small>{review.step_id} · {time(review.submitted_at)}</small></div>
          <dl><dt>Submitted answer</dt><dd><pre>{JSON.stringify(review.answer, null, 2)}</pre></dd></dl>
          <details><summary>Question context</summary><pre>{JSON.stringify(review.question, null, 2)}</pre></details>
          {review.reviewed_at && <p>Reviewed {new Date(review.reviewed_at).toLocaleString()}{review.selected_tier ? ` · ${review.selected_tier} · score change ${review.points_delta} · depth +${review.depth_delta}` : ''}</p>}
          {status === 'pending' && team && !state.finalized_at && <div className="ops-actions">
            <button className="ops-primary" onClick={() => open({ action: 'approve_review', label: titles.approve_review, review, team })}>Approve</button>
            <button onClick={() => open({ action: 'reject_review', label: titles.reject_review, review, team })}>Reject</button>
          </div>}
        </article>
      })}
      {(page > 0 || query.data?.length === 50) && <div className="ops-actions">
        <button disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
        <span>Page {page + 1}</span><button disabled={query.data?.length !== 50} onClick={() => setPage(page + 1)}>Next</button>
      </div>}
    </div>
  </section>
}

function Standings({ token }: { token: string }) {
  const query = useQuery({
    queryKey: ['operations-standings', token], gcTime: 0, retry: false,
    queryFn: ({ signal }) => operation<components['schemas']['Leaderboard']>('/api/v1/leaderboard', token, undefined, signal),
  })
  const data = query.data
  return <section className="ops-panel">
    <div className="ops-panel-header"><div><h2>Competition standings</h2>
      <p>{data?.finalized ? 'Final results' : 'Provisional standings · Pending reviews carry no review credit'}</p>
    </div></div>
    {query.error && <p className="ops-error ops-panel-body" role="alert">{query.error.message}</p>}
    <div className="ops-table-scroll" role="region" tabIndex={0} aria-label="Organiser standings">
      <table><thead><tr><th scope="col">Rank</th><th scope="col">Participant</th><th scope="col">Score</th>
        <th scope="col">Dive depth</th><th scope="col">Elapsed</th><th scope="col">Hints</th><th scope="col">Progress</th></tr></thead>
        <tbody>{data?.entries.map(row => <tr key={row.rank}>
          <td>{row.rank}</td><th scope="row">{row.team_handle}</th><td className="ops-score">{row.total}</td>
          <td>{row.depth}</td><td>{elapsed(row.elapsed_ms)}</td><td>{row.hints_used}</td>
          <td><span className="ops-pill" data-tone={row.completed ? 'completed' : 'active'}>{row.completed ? 'Completed' : 'Active'}</span></td>
        </tr>)}
        {!data?.entries.length && <tr><td colSpan={7}>{query.isPending ? 'Loading standings…' : 'No standings to show.'}</td></tr>}
        </tbody>
      </table>
    </div>
  </section>
}

function Policy({ state }: { state: State }) {
  return <section className="ops-panel">
    <div className="ops-panel-header"><div><h2>Event policy</h2><p>Version {state.policy.version} · Gameplay policy is pinned to this event.</p></div></div>
    <div className="ops-panel-body">
      <p>{Object.entries(state.policy.round_duration_seconds).map(([round, duration]) =>
        `${round.toUpperCase()} ${duration === null ? 'untimed' : elapsed(duration * 1000)}`).join(' · ')}</p>
    </div>
    <div className="ops-table-scroll" role="region" tabIndex={0} aria-label="Puzzle policy table"><table>
      <thead><tr><th scope="col">Puzzle</th><th scope="col">Attempt limit</th><th scope="col">Hint costs</th>
        <th scope="col">Assistance deduction</th><th scope="col">Timeout action</th><th scope="col">Timeout credit cap</th></tr></thead>
      <tbody>{Object.entries(state.policy.puzzles).map(([id, rule]) => <tr key={id}><th scope="row">{human(id)}</th>
        <td>{rule.attempt_limit ?? 'Unlimited'}</td><td>{rule.hint_costs.join(', ') || 'None'}</td>
        <td>{rule.assistance_penalty}</td><td>{human(rule.timeout_action)}</td><td>{rule.timeout_credit_cap}</td></tr>)}</tbody>
    </table></div>
  </section>
}

function Activity({ state }: { state: State }) {
  const teams = new Map(state.teams.map(team => [team.team_id, team.display_name]))
  return <aside className="ops-activity" aria-label="Operational signals">
    <section className="ops-panel"><div className="ops-panel-header"><h2>Activity</h2></div>
      <ul>{state.activity.length ? state.activity.map((item, index) => <li key={index}>
        <div><strong>{human(item.kind)}</strong><small>{item.team_id ? teams.get(item.team_id) : 'Event'}</small></div><time dateTime={item.at}>{time(item.at)}</time>
      </li>) : <li className="ops-muted">No recent intervention signals.</li>}</ul>
    </section>
    <section className="ops-panel"><div className="ops-panel-header"><h2>Recent errors</h2></div>
      <ul>{state.errors.length ? state.errors.map((item, index) => <li key={index}>
        <strong>{human(item.kind)}</strong><time dateTime={item.at}>{time(item.at)}</time>
      </li>) : <li className="ops-muted">No recent server errors.</li>}</ul>
    </section>
  </aside>
}

function CredentialDelivery({ credentials, dismiss }: {
  credentials: NonNullable<Result['credentials']>; dismiss: () => void
}) {
  function exportCsv() {
    const body = ['participant_id,display_name,set_id,code', ...credentials.map(row =>
      [row.team_id, row.display_name, row.set_id, row.code].map(csvCell).join(','))].join('\r\n')
    downloadBlob('reality-shift-participant-credentials.csv', new Blob([body], { type: 'text/csv;charset=utf-8' }))
  }
  return <section className="ops-panel ops-delivery" aria-labelledby="ops-delivery-heading">
    <div className="ops-panel-header"><div><h2 id="ops-delivery-heading">One-time participant credentials</h2>
      <p>Save and distribute these codes privately before dismissing this panel or leaving the console.</p></div>
      <div className="ops-actions"><button className="ops-primary" onClick={exportCsv}>Download credentials CSV</button>
        <button onClick={dismiss}>Dismiss codes</button></div></div>
    <div className="ops-table-scroll" tabIndex={0} role="region" aria-label="New participant credentials"><table>
      <thead><tr><th scope="col">Participant</th><th scope="col">Set</th><th scope="col">Code</th></tr></thead>
      <tbody>{credentials.map(row => <tr key={row.team_id}><th scope="row">{row.display_name}</th><td>{row.set_id}</td><td><code>{row.code}</code></td></tr>)}</tbody>
    </table></div>
  </section>
}

export default function Admin() {
  const [session, setSession] = useState<Session | null>(null)
  const leave = useCallback(() => setSession(null), [])
  return session ? <Console token={session.access_token} leave={leave}/> : <Access onEnter={setSession}/>
}

function Console({ token, leave }: { token: string; leave: () => void }) {
  const [tab, setTab] = useState<'teams' | 'reviews' | 'standings' | 'policy'>('teams')
  const [projector, setProjector] = useState(false)
  const [draft, setDraft] = useState<Draft>()
  const [feedback, setFeedback] = useState('')
  const [exportError, setExportError] = useState('')
  const [signingOut, setSigningOut] = useState(false)
  const [credentials, setCredentials] = useState<Result['credentials']>()
  const pending = useRef<{ signature: string; body: Record<string, unknown> } | undefined>(undefined)
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: ['operations-state', token], gcTime: 0, retry: false, refetchInterval: 60000,
    queryFn: ({ signal }) => operation<State>('/api/v1/organiser/state', token, undefined, signal),
  })
  const refresh = useCallback(() => {
    void query.refetch()
    void queryClient.invalidateQueries({ queryKey: ['operations-reviews', token] })
    void queryClient.invalidateQueries({ queryKey: ['operations-standings', token] })
  }, [query.refetch, queryClient, token])
  const streamStatus = useOperationsStream('admin', token, !projector, refresh, leave)
  const unauthorized = query.error instanceof ApiError && [401, 403].includes(query.error.status)
  useEffect(() => { if (unauthorized) leave() }, [unauthorized, leave])
  const state = query.data

  async function run(selected: Draft, reason: string, parameters: Record<string, unknown>) {
    if (!state) throw new Error('Wait for the event snapshot.')
    const signature = JSON.stringify([selected.action, selected.team?.team_id, parameters, reason])
    const body = pending.current?.signature === signature ? pending.current.body : {
      request_id: crypto.randomUUID(), expected_revision: state.revision,
      action: selected.action, reason, confirmed: true, parameters,
      ...(selected.team ? { team_id: selected.team.team_id, expected_team_revision: selected.team.revision } : {}),
    }
    pending.current = { signature, body }
    try {
      const result = await operation<Result>('/api/v1/organiser/actions', token, body)
      pending.current = undefined
      if (result.credentials?.length) setCredentials(result.credentials)
      setFeedback(result.delivery_already_consumed
        ? 'The command was applied. If the code was lost, replace it from the participant’s controls.'
        : `${selected.label} applied.`)
      setDraft(undefined)
      refresh()
    } catch (error) {
      if (error instanceof ApiError) {
        if ([401, 403].includes(error.status)) leave()
        if (error.status < 500 && ![408, 429].includes(error.status)) pending.current = undefined
        if (error.status === 409) {
          refresh()
          if (error.code === 'stale_revision') {
            throw new Error('The snapshot changed. Close this dialog, review the updated participant, and try again.', { cause: error })
          }
        }
      }
      throw error
    }
  }

  async function exportResults() {
    setExportError('')
    try {
      const response = await apiFetch('/api/v1/organiser/results.csv', {}, token)
      if ([401, 403].includes(response.status)) { leave(); return }
      if (!response.ok) throw new Error('Unable to download final results.')
      downloadBlob('reality-shift-results.csv', await response.blob())
    } catch (error) {
      setExportError(error instanceof Error ? error.message : 'Export failed.')
    }
  }

  async function exportReport(teamId: string) {
    setExportError('')
    try {
      const response = await apiFetch(`/api/v1/organiser/participants/${teamId}/final-report`, {}, token)
      if ([401, 403].includes(response.status)) { leave(); return }
      if (!response.ok) throw new Error('Unable to download investigation report.')
      downloadBlob(`investigation-${teamId}.json`, await response.blob())
    } catch (error) {
      setExportError(error instanceof Error ? error.message : 'Report download failed.')
    }
  }

  async function signOut() {
    setSigningOut(true)
    setExportError('')
    try {
      const response = await apiFetch('/api/v1/auth/session', { method: 'DELETE' }, token)
      if (!response.ok && response.status !== 401) throw new Error('Could not sign out. Try again.')
      leave()
    } catch {
      setExportError('Could not sign out. Try again.')
    } finally {
      setSigningOut(false)
    }
  }

  if (projector) return <BoardView token={token} revoked={leave} exit={() => setProjector(false)}/>
  const visibilityNames = { hidden: 'Hidden', visible: 'Visible live', final_only: 'After finalization' }
  const attention = state?.teams.filter(needsAttention).length
  return <main className="ops">
    <header className="ops-header">
      <div className="ops-brand"><span aria-hidden="true"/> Reality Shift <small>Organiser</small></div>
      <div className="ops-actions">
        <button onClick={() => setProjector(true)} disabled={!!credentials?.length}>Projector view ↗</button>
        <button disabled={signingOut || !!credentials?.length} onClick={() => void signOut()}>{signingOut ? 'Signing out…' : 'Sign out'}</button>
      </div>
    </header>
    <div className="ops-content">
      <div className="ops-heading"><div><p className="ops-kicker">Event operations</p><h1>Organiser console</h1></div>
        <div className="ops-actions"><span className="ops-pill" data-tone={streamStatus === 'Live' && !query.error ? 'active' : ''}>{query.error ? 'Disconnected' : streamStatus}</span>
          <button onClick={refresh}>Refresh</button></div></div>
      {query.error && <p role="alert" className="ops-error">{query.error.message} Showing the last available snapshot.</p>}
      {!state && !query.error && <p>Loading event state…</p>}
      {state && <>
        <div className="ops-stats">
          {[
            ['Registered', state.registered], ['Ready in lobby', state.ready], ['Signed in', state.signed_in],
            ['Investigating', state.active], ['Completed', state.completed],
            ['Need attention', attention], ['Pending reviews', state.pending_reviews],
          ].map(([label, value]) => <div key={label}><span>{label}</span><strong>{value}</strong></div>)}
        </div>
        <section className="ops-event" aria-label="Event controls">
          <div><strong>{state.finalized_at ? 'Results finalized' : state.submissions_frozen ? 'Submissions frozen' : state.opened_at ? 'Investigation open' : 'Lobby open · Gameplay closed'}</strong>
            <p>Leaderboard · {visibilityNames[state.visibility]}</p></div>
          <div className="ops-actions">
            {!state.opened_at && !state.finalized_at && <button className="ops-primary"
              onClick={() => setDraft({ action: 'open_event', label: titles.open_event })}>Open investigation</button>}
            {!state.finalized_at && <button className={state.submissions_frozen ? 'ops-primary' : 'ops-danger'}
              onClick={() => { const action = state.submissions_frozen ? 'unfreeze' : 'freeze'; setDraft({ action, label: titles[action] }) }}>{state.submissions_frozen ? 'Unfreeze submissions' : 'Freeze submissions'}</button>}
            <button onClick={() => setDraft({ action: 'set_visibility', label: titles.set_visibility })}>Board visibility</button>
            {state.finalized_at ? <button className="ops-primary" onClick={() => void exportResults()}>Export final CSV</button>
              : <button onClick={() => setDraft({ action: 'finalize', label: titles.finalize })}>Finalize results</button>}
          </div>
        </section>
        {exportError && <p role="alert" className="ops-error">{exportError}</p>}
        {feedback && <p role="status" className="ops-feedback">{feedback}</p>}
        {credentials?.length ? <CredentialDelivery credentials={credentials} dismiss={() => setCredentials(null)}/> : null}
        <nav className="ops-nav" aria-label="Console sections">
          <div className="ops-actions">
            <button aria-current={tab === 'teams' ? 'page' : undefined} onClick={() => setTab('teams')}>Participants</button>
            <button aria-current={tab === 'reviews' ? 'page' : undefined} onClick={() => setTab('reviews')}>Review queue <span>{state.pending_reviews}</span></button>
            <button aria-current={tab === 'standings' ? 'page' : undefined} onClick={() => setTab('standings')}>Standings</button>
            <button aria-current={tab === 'policy' ? 'page' : undefined} onClick={() => setTab('policy')}>Event policy</button>
          </div>
          {!state.finalized_at && <button className="ops-primary" disabled={!!credentials?.length} onClick={() => setDraft({ action: 'create_teams', label: titles.create_teams })}>+ Create participants</button>}
        </nav>
        <div className="ops-grid">
          {tab === 'teams' && <TeamTable state={state} open={setDraft} credentialsPending={!!credentials?.length} exportReport={teamId => void exportReport(teamId)}/>}
          {tab === 'reviews' && <ReviewQueue token={token} state={state} open={setDraft}/>}
          {tab === 'standings' && <Standings token={token}/>}
          {tab === 'policy' && <Policy state={state}/>}
          <Activity state={state}/>
        </div>
        <p className="ops-updated">Snapshot at <time dateTime={state.server_time}>{time(state.server_time)}</time> · Session status reflects valid sign-ins and open gameplay streams.</p>
        {draft && <CommandDialog draft={draft} state={state} close={() => setDraft(undefined)} run={run}/>}
      </>}
    </div>
  </main>
}
