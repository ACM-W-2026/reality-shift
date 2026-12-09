import { apiFetch } from '../../services/api'
import { readSse } from '../../services/sse'
import type { components } from '../../types/api.generated'

type StreamEvent = components['schemas']['StreamEvent']

function pause(ms: number, signal: AbortSignal) {
  return new Promise<void>(resolve => {
    if (signal.aborted) return resolve()
    function finish() {
      window.clearTimeout(id)
      signal.removeEventListener('abort', finish)
      resolve()
    }
    const id = window.setTimeout(finish, ms)
    signal.addEventListener('abort', finish, { once: true })
  })
}

export function subscribeTeam(token: string, callbacks: {
  status: (status: string) => void
  connected: () => void
  revoked: () => void
  event: (event: StreamEvent) => void
}) {
  const controller = new AbortController()
  const { signal } = controller
  async function run() {
    let delay = 500
    while (!signal.aborted) {
      let retryAfter = 0
      try {
        const response = await apiFetch('/api/v1/stream/team', { signal, headers: { Accept: 'text/event-stream' } }, token)
        if (signal.aborted) return
        if (response.status === 401 || response.status === 403) { callbacks.revoked(); return }
        if (!response.ok) {
          retryAfter = Number(response.headers.get('Retry-After')) * 1000 || 0
          throw new Error('Stream unavailable')
        }
        callbacks.status('Connected')
        callbacks.connected()
        for await (const message of readSse(response)) {
          if (signal.aborted) return
          const event = JSON.parse(message.data) as StreamEvent
          if (event.kind === 'session_revoked') { callbacks.revoked(); return }
          callbacks.event(event)
          delay = 500
        }
      } catch {
        if (signal.aborted) return
      }
      if (signal.aborted) return
      callbacks.status('Reconnecting')
      await pause(Math.max(retryAfter, delay * (0.8 + Math.random() * 0.4)), signal)
      delay = Math.min(delay * 2, 30000)
    }
  }
  void run()
  return () => controller.abort()
}
