import { useCallback, useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { apiFetch, ApiError } from '../../services/api'
import type { components } from '../../types/api.generated'
import { Access } from '../admin/Access'
import type { Session } from '../admin/Access'
import { operation, useOperationsStream } from '../admin/client'
import './board.css'

type Board = components['schemas']['Leaderboard']
const PAGE_SIZE = 9

export function elapsed(ms: number) {
  const seconds = Math.floor(ms / 1000)
  const minutes = Math.floor(seconds / 60)
  return `${minutes}:${String(seconds % 60).padStart(2, '0')}`
}

export function BoardView({ token, revoked, exit }: { token: string; revoked: () => void; exit: () => void | Promise<void> }) {
  const [page, setPage] = useState(0)
  const [actionError, setActionError] = useState('')
  const [exiting, setExiting] = useState(false)
  const query = useQuery<Board>({
    queryKey: ['operations-board', token], gcTime: 0, retry: false,
    // Recheck a hidden board and recover from a dropped notice.
    refetchInterval: query => query.state.data?.accessible === false ? 20000 : 60000,
    queryFn: ({ signal }) => operation<Board>('/api/v1/leaderboard', token, undefined, signal),
  })
  const refresh = useCallback(() => { void query.refetch() }, [query.refetch])
  const status = useOperationsStream('board', token, !!query.data?.accessible, refresh, revoked)
  const authFailure = query.error instanceof ApiError && [401, 403].includes(query.error.status)
  useEffect(() => { if (authFailure) revoked() }, [authFailure, revoked])
  const data = query.error ? undefined : query.data
  const entries = data?.entries ?? []
  const totalPages = Math.max(1, Math.ceil(entries.length / PAGE_SIZE))
  const activePage = Math.min(page, totalPages - 1)
  return <main className="rs-board">
    <header className="rs-board-header">
      <div className="rs-board-brand"><i aria-hidden="true"/>Reality Shift</div>
      <div className="rs-board-controls">
        <button onClick={() => {
          setActionError('')
          const result = document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen()
          void result.catch(() => setActionError('Fullscreen is unavailable in this browser.'))
        }}>Toggle fullscreen</button>
        <button disabled={exiting} onClick={() => {
          setExiting(true)
          setActionError('')
          void Promise.resolve(exit()).catch(() => setActionError('Could not exit. Try again.')).finally(() => setExiting(false))
        }}>Exit board</button>
      </div>
    </header>
    {actionError && <p role="alert">{actionError}</p>}
    <div className="rs-board-title"><div><p>Competition standings</p><h1>Leaderboard</h1></div>
      <div className="rs-board-badges">
        <span>{data?.finalized ? 'Final results' : 'Provisional'}</span>
        <span data-live={status === 'Live'}>{query.error ? 'Disconnected' : status}</span>
      </div>
    </div>
    {query.error ? <p role="alert" className="rs-board-empty">Standings unavailable. <button onClick={refresh}>Retry</button></p>
      : !data ? <p className="rs-board-empty">Connecting to standings…</p>
      : !data.accessible ? <p className="rs-board-empty">{data.visibility === 'final_only' ? 'Standings will appear after the event is finalized.' : 'Standings are currently hidden.'}</p>
      : entries.length === 0 ? <p className="rs-board-empty">Standings will appear once participants begin.</p>
      : <div className="rs-board-scroll" role="region" aria-label="Leaderboard standings" tabIndex={0}><table>
        <thead><tr><th scope="col">Rank</th><th scope="col">Investigator</th><th scope="col">Score</th><th scope="col">Dive depth</th><th scope="col">Elapsed</th><th scope="col">Hints</th></tr></thead>
        <tbody>{entries.slice(activePage * PAGE_SIZE, (activePage + 1) * PAGE_SIZE).map(entry =>
          <tr key={entry.rank} data-podium={entry.rank <= 3}>
            <td className="rs-board-rank">{String(entry.rank).padStart(2, '0')}</td>
            <th scope="row">{entry.team_handle}</th><td className="rs-board-score">{entry.total}</td>
            <td>{entry.depth}</td><td>{elapsed(entry.elapsed_ms)}</td><td>{entry.hints_used}</td>
          </tr>)}</tbody>
      </table></div>}
    <footer className="rs-board-footer">
      <p>{data?.accessible && !data.finalized ? 'Pending Deep Dive reviews can change scores and ranks.' : ''}</p>
      {totalPages > 1 && <div className="rs-board-controls">
        <button disabled={activePage === 0} onClick={() => setPage(activePage - 1)}>Previous</button>
        <span>Page {activePage + 1} of {totalPages}</span>
        <button disabled={activePage + 1 === totalPages} onClick={() => setPage(activePage + 1)}>Next</button>
      </div>}
    </footer>
  </main>
}

export default function BoardPage() {
  const [session, setSession] = useState<Session | null>(null)
  const leave = useCallback(() => setSession(null), [])
  if (!session) return <Access board onEnter={setSession}/>
  return <BoardView token={session.access_token} revoked={leave} exit={async () => {
    const response = await apiFetch('/api/v1/auth/session', { method: 'DELETE' }, session.access_token)
    if (!response.ok && response.status !== 401) throw new Error('Could not revoke the board session.')
    leave()
  }}/>
}
