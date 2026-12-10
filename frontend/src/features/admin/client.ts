import { useEffect, useState } from 'react'
import { apiFetch, ApiError } from '../../services/api'
import { readSse } from '../../services/sse'

export async function operation<T>(path: `/${string}`, token?: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await apiFetch(path, {
    signal,
    ...(body === undefined ? {} : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }),
  }, token)
  const payload = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(
    response.status, payload?.error?.code ?? 'request_failed',
    payload?.error?.message ?? 'The server could not complete the request.',
  )
  if (payload === null) throw new Error('Unexpected server response.')
  return payload
}

function wait(ms: number, signal: AbortSignal) {
  return new Promise<void>(resolve => {
    if (signal.aborted) return resolve()
    function finish() {
      clearTimeout(timer)
      signal.removeEventListener('abort', finish)
      resolve()
    }
    const timer = window.setTimeout(finish, ms)
    signal.addEventListener('abort', finish, { once: true })
  })
}

export function useOperationsStream(
  audience: 'admin' | 'board', token: string, enabled: boolean,
  refresh: () => void, revoked: () => void,
) {
  const [status, setStatus] = useState('Connecting')
  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    const { signal } = controller
    let refreshTimer: number | undefined
    let lastRevision: number | null | undefined
    function scheduleRefresh() {
      if (refreshTimer !== undefined) return
      refreshTimer = window.setTimeout(() => {
        refreshTimer = undefined
        if (!signal.aborted) refresh()
      }, audience === 'board' ? 2000 : 600)
    }
    async function connect() {
      let delay = 500
      while (!signal.aborted) {
        let retryAfter = 0
        try {
          const response = await apiFetch(`/api/v1/stream/${audience}`, {
            signal, headers: { Accept: 'text/event-stream' },
          }, token)
          if (signal.aborted) return
          if (response.status === 401) { revoked(); return }
          if (response.status === 403) {
            if (audience === 'admin') revoked()
            else scheduleRefresh()
            return
          }
          if (!response.ok) {
            retryAfter = Number(response.headers.get('Retry-After')) * 1000 || 0
            throw new Error('Stream unavailable')
          }
          setStatus('Live')
          scheduleRefresh()
          for await (const frame of readSse(response)) {
            if (signal.aborted) return
            if (frame.event === 'session_revoked') {
              // A board subscription can also end when its visibility changes.
              if (audience === 'admin') revoked()
              else { setStatus('Reconnecting'); scheduleRefresh() }
              break
            }
            if (frame.event === 'sync') {
              try {
                const payload = JSON.parse(frame.data) as { revision?: number | null }
                if (typeof payload.revision === 'number') {
                  if (lastRevision !== undefined && payload.revision !== lastRevision) scheduleRefresh()
                  lastRevision = payload.revision
                }
              } catch {
                scheduleRefresh()
              }
            } else {
              scheduleRefresh()
            }
            delay = 500
          }
        } catch {
          if (signal.aborted) return
        }
        if (signal.aborted) return
        setStatus('Reconnecting')
        await wait(Math.max(retryAfter, delay * (0.5 + Math.random())), signal)
        delay = Math.min(delay * 2, 30000)
      }
    }
    void connect()
    return () => {
      controller.abort()
      window.clearTimeout(refreshTimer)
    }
  }, [audience, enabled, refresh, revoked, token])
  return enabled ? status : 'Standby'
}

export function downloadBlob(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function csvCell(value: string) {
  const safe = /^[=+\-@＝＋－＠]/u.test(value.trimStart()) || /^[\r\t\n]/u.test(value) ? "'" + value : value
  return '"' + safe.replaceAll('"', '""') + '"'
}
