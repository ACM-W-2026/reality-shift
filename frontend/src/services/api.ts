const origin = import.meta.env.VITE_API_ORIGIN ??
  (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')

export class ApiError extends Error {
  constructor(readonly status: number, readonly code: string, message = code) {
    super(message)
  }
}

export function apiFetch(path: `/${string}`, options: RequestInit = {}, token?: string) {
  const headers = new Headers(options.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  return fetch(origin + path, { ...options, headers, credentials: 'omit' })
}

export async function getJson<T>(path: `/${string}`, signal?: AbortSignal): Promise<T> {
  const response = await apiFetch(path, { signal })
  const body = await response.json()
  if (!response.ok) throw new ApiError(response.status, body?.error?.code ?? 'request_failed')
  return body as T
}
