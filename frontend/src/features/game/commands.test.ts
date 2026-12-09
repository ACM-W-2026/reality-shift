import { afterEach, expect, test, vi } from 'vitest'
import { request } from './commands'

afterEach(() => vi.unstubAllGlobals())

test.each([
  [408, 'request_timeout', 'The request timed out. Retry the same action.'],
  [413, 'request_too_large', 'The submission is too large. Reduce its size and try again.'],
])('preserves HTTP %i and explains how to recover', async (status, code, message) => {
  vi.stubGlobal('fetch', async () => Response.json({ error: { code } }, { status }))
  await expect(request('/api/v1/state', 'test-bearer')).rejects.toMatchObject({ status, code, message })
})
