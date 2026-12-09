import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { apiFetch, getJson } from '../services/api'
import { readSse } from '../services/sse'

function useHealth(check: 'live' | 'ready') {
  return useQuery({
    queryKey: ['health', check],
    queryFn: ({ signal }) => getJson<{ status: 'ok' }>(`/health/${check}`, signal),
    retry: false,
  })
}

export default function Connectivity() {
  const live = useHealth('live')
  const ready = useHealth('ready')
  const [streamStatus, setStreamStatus] = useState('Connecting')

  useEffect(() => {
    const controller = new AbortController()
    async function checkStream() {
      const response = await apiFetch('/dev/stream', { signal: controller.signal })
      let count = 0
      for await (const frame of readSse(response)) {
        if (frame.event === 'smoke') {
          count += 1
          setStreamStatus(`Received ${count} events`)
        }
      }
      if (count !== 2) throw new Error('Incomplete stream')
    }

    void checkStream().catch(() => {
      if (!controller.signal.aborted) setStreamStatus('Unavailable')
    })
    return () => controller.abort()
  }, [])

  return (
    <main className="mx-auto max-w-xl p-8">
      <h1 className="text-3xl font-semibold">Development connectivity</h1>
      <dl className="mt-6 grid grid-cols-2 gap-3" aria-live="polite">
        <dt>API</dt><dd>{live.isPending ? 'Checking' : live.isSuccess ? 'Online' : 'Unavailable'}</dd>
        <dt>PostgreSQL</dt><dd>{ready.isPending ? 'Checking' : ready.isSuccess ? 'Connected' : 'Unavailable'}</dd>
        <dt>Event stream</dt><dd>{streamStatus}</dd>
      </dl>
    </main>
  )
}
