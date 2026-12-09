import { expect, test } from 'vitest'
import { readSse } from './sse'

test('ignores heartbeats and decodes split frames', async () => {
  const chunks = [': heartbeat\n\nevent: smoke\nda', 'ta: first\ndata: second\n\n']
  const body = new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(new TextEncoder().encode(chunk))
      controller.close()
    },
  })
  const response = new Response(body, { headers: { 'Content-Type': 'text/event-stream' } })
  const messages = []
  for await (const message of readSse(response)) messages.push(message)
  expect(messages).toEqual([{ event: 'smoke', data: 'first\nsecond' }])
})

test('rejects a non-stream response', async () => {
  await expect(readSse(new Response('{}')).next()).rejects.toThrow('Stream unavailable')
})
