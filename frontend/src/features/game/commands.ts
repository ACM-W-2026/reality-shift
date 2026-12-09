import { ApiError, apiFetch } from '../../services/api'
import type { components } from '../../types/api.generated'

export type TeamState = components['schemas']['TeamState']
export type Mutation = components['schemas']['Mutation']
export type Question = components['schemas']['QuestionView']
export type Submission = components['schemas']['Submission']
export type SubmissionResult = components['schemas']['SubmissionResult']

export async function request<T>(path: `/${string}`, token: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await apiFetch(path, body === undefined ? { signal } : {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  }, token)
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const messages: Record<number, string> = {
      408: 'The request timed out. Retry the same action.',
      413: 'The submission is too large. Reduce its size and try again.',
      429: 'Too many requests. Wait briefly and retry.',
    }
    throw new ApiError(response.status, data?.error?.code ?? 'request_failed',
      messages[response.status] ?? data?.error?.message ?? 'The secure channel is unavailable.')
  }
  if (data === null) throw new Error('The server response was interrupted. Retry the same action.')
  return data as T
}

export async function fetchEvidence(assetId: string, token: string) {
  const base = `/api/v1/evidence/assets/${encodeURIComponent(assetId)}` as const
  const grant = await request<components['schemas']['AssetGrant']>(`${base}/grant`, token)
  const prefix = `${base}/content/`
  if (!grant.url.startsWith(prefix) || !/^[\w-]+$/.test(grant.url.slice(prefix.length))) {
    throw new Error('The evidence link is invalid.')
  }
  const response = await apiFetch(grant.url as `/${string}`, { redirect: 'error' }, token)
  if (!response.ok) throw new ApiError(response.status, 'asset_unavailable', 'Evidence could not be downloaded. Try again.')
  return response.blob()
}

export function saveEvidence(assetId: string, blob: Blob) {
  const extensions: Record<string, string> = {
    'image/png': '.png', 'image/jpeg': '.jpg', 'image/webp': '.webp',
    'application/pdf': '.pdf', 'text/plain': '.txt',
  }
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = assetId + (extensions[blob.type] ?? '')
  anchor.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
