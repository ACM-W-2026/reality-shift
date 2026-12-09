export interface SseMessage {
  event: string
  data: string
}

// The API emits LF-terminated frames. The decoder preserves split UTF-8 characters.
export async function* readSse(response: Response): AsyncGenerator<SseMessage> {
  if (!response.ok || !response.body ||
    !response.headers.get('Content-Type')?.startsWith('text/event-stream')) {
    throw new Error('Stream unavailable')
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) return
      buffer += value
      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        if (boundary > 64 * 1024) throw new Error('SSE frame is too large')
        const lines = buffer.slice(0, boundary).split('\n')
        buffer = buffer.slice(boundary + 2)
        const data = lines.filter((line) => line.startsWith('data:'))
        const event = lines.find((line) => line.startsWith('event:'))
        if (data.length) {
          yield {
            event: event?.slice(6).replace(/^ /, '') || 'message',
            data: data.map((line) => line.slice(5).replace(/^ /, '')).join('\n'),
          }
        }
        boundary = buffer.indexOf('\n\n')
      }
      if (buffer.length > 64 * 1024) throw new Error('SSE frame is too large')
    }
  } finally {
    try {
      await reader.cancel()
    } finally {
      reader.releaseLock()
    }
  }
}
