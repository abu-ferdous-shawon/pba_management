/** Thin fetch wrapper: same-origin cookies, CSRF header, and typed, friendly errors. */

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: { field: string; message: string }[]
  readonly requestId: string | null

  constructor(
    status: number,
    code: string,
    message: string,
    details: { field: string; message: string }[] = [],
    requestId: string | null = null,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
    this.requestId = requestId
  }

  /** True when the request never reached the server (offline, DNS, server down). */
  get isNetwork(): boolean {
    return this.status === 0
  }
}

let csrfToken: string | null = null

export function setCsrfToken(token: string | null): void {
  csrfToken = token
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'
  body?: unknown
  signal?: AbortSignal
  headers?: Record<string, string>
}

const SAFE = new Set(['GET', 'HEAD', 'OPTIONS'])

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method ?? 'GET'
  const headers: Record<string, string> = { Accept: 'application/json', ...options.headers }
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  if (!SAFE.has(method) && csrfToken) headers['X-CSRF-Token'] = csrfToken

  let response: Response
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers,
      credentials: 'same-origin',
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: options.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'network', 'We cannot reach the server. Check your connection.')
  }

  if (response.status === 204) return undefined as T
  const text = await response.text()
  const data: unknown = text ? safeJson(text) : null

  if (!response.ok) {
    const err = (data as { error?: Record<string, unknown> } | null)?.error
    throw new ApiError(
      response.status,
      typeof err?.code === 'string' ? err.code : `http_${response.status}`,
      typeof err?.message === 'string' ? err.message : 'Something went wrong. Please try again.',
      Array.isArray(err?.details) ? (err.details as ApiError['details']) : [],
      typeof err?.request_id === 'string' ? err.request_id : null,
    )
  }
  return data as T
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text)
  } catch {
    return null
  }
}
