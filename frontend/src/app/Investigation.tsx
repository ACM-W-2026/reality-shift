import { useCallback, useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, apiFetch } from '../services/api'
import { fetchEvidence, request } from '../features/game/commands'
import type { Mutation, SubmissionResult, TeamState } from '../features/game/commands'
import { subscribeTeam } from '../features/game/stream'
import LiveWorkspace from '../features/game/LiveWorkspace'
import type { components } from '../types/api.generated'

type Session = components['schemas']['Session']
const localTime = () => performance.timeOrigin + performance.now()

export default function Investigation({ session, leave }: { session: Session; leave: (message?: string) => void }) {
  const [status, setStatus] = useState('Connecting')
  const [streamOffset, setStreamOffset] = useState<number>()
  const [key] = useState(() => ['team-state', crypto.randomUUID()] as const)
  const pending = useRef<{ signature: string; body: Mutation } | undefined>(undefined)
  const inFlight = useRef(false)
  const assets = useRef(new Map<string, Promise<Blob>>())
  useEffect(() => {
    const cache = assets.current
    return () => cache.clear()
  }, [session.access_token])
  const client = useQueryClient()
  const token = session.access_token
  const revoked = useCallback(() => {
    client.removeQueries({ queryKey: key })
    leave('Your session ended. Enter your investigator access code to recover your progress.')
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
        if (!current || event.revision === null
          || (current.phase === 'lobby' && event.kind === 'sync')
          || (event.revision !== null && event.revision > current.revision)
          || (event.revision === current.revision && deadline !== snapshotDeadline)) {
          void client.invalidateQueries({ queryKey: key })
        }
      },
    })
    return stop
  }, [token, key, client, revoked])

  const timer = query.data?.question?.timer
  const timerOffset = streamOffset ?? (query.data ? Date.parse(query.data.server_time) - query.dataUpdatedAt : 0)
  const refetch = query.refetch
  useEffect(() => {
    if (timer?.status !== 'running' || !timer.deadline_at) return
    const delay = Date.parse(timer.deadline_at) - (localTime() + timerOffset)
    const refresh = window.setTimeout(() => void refetch(), Math.max(0, delay) + 150)
    return () => window.clearTimeout(refresh)
  }, [timer?.deadline_at, timer?.status, timerOffset, refetch])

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
  return <LiveWorkspace state={state} status={status} clockOffset={clockOffset} onRefresh={() => void query.refetch()}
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
      const cache = assets.current
      let download = cache.get(id)
      if (!download) {
        download = fetchEvidence(id, token)
        cache.set(id, download)
      }
      try { return await download }
      catch (error) {
        if (cache.get(id) === download) cache.delete(id)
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
