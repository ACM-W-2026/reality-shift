import type { QueryClient } from '@tanstack/react-query'
import { apiFetch } from '../../services/api'
import { readSse } from '../../services/sse'
import type { components } from '../../types/api.generated'

type StreamEvent = components['schemas']['StreamEvent']
type TeamState = components['schemas']['TeamState']
export function subscribeTeam(token: string, client: QueryClient, onStatus: (s: string) => void, onRevoked: () => void, onClock: (time: string) => void) {
  const controller = new AbortController()
  const run = async () => {
    let delay = 500
    while (!controller.signal.aborted) {
      try {
        onStatus('Connecting')
        const response = await apiFetch('/api/v1/stream/team', { signal: controller.signal, headers: { Accept: 'text/event-stream' } }, token)
        if (response.status === 401 || response.status === 403) { onRevoked(); return }
        if (!response.ok) {
          const retry = Number(response.headers.get('Retry-After'))
          if (Number.isFinite(retry) && retry > 0) delay = Math.min(retry * 1000, 30000)
          throw new Error('Stream unavailable')
        }
        onStatus('Connected')
        delay = 500
        // Subscribe first; an event arriving during the snapshot fetch causes another invalidation.
        void client.invalidateQueries({ queryKey: ['team-state'] })
        for await (const message of readSse(response)) {
          const event = JSON.parse(message.data) as StreamEvent
          if (event.kind === 'session_revoked') { onRevoked(); return }
          if (event.server_time) onClock(event.server_time)
          const state = client.getQueryData<TeamState>(['team-state'])
          if (event.revision !== null && (!state || event.revision > state.revision)) void client.invalidateQueries({ queryKey: ['team-state'] })
        }
      } catch { if (controller.signal.aborted) return }
      onStatus('Reconnecting')
      await new Promise<void>(resolve => { const id = window.setTimeout(resolve, delay * (0.8 + Math.random() * 0.4)); controller.signal.addEventListener('abort', () => { clearTimeout(id); resolve() }, { once: true }) })
      delay = Math.min(delay * 2, 30000)
    }
  }
  void run()
  return () => controller.abort()
}
