/**
 * The one way the app talks to the API. Every failure becomes an ApiError with a
 * `code`: the API's own error codes (starting, busy, rate_limited, not_found, ...),
 * or 'network' when there was no usable answer (offline, a proxy's HTML page).
 */

export class ApiError extends Error {
  readonly status: number // HTTP status; 0 = no answer at all
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

type Params = Record<string, string | number | boolean | undefined>
type Options = { timeoutMs?: number }

/** Where the API lives: VITE_API_BASE at build time (Task 11: the site and the API are two
 *  addresses), or '' = this page's own origin (local dev, tests). Read at call time. */
export function apiBase(): string {
  return (import.meta.env.VITE_API_BASE ?? '').replace(/\/+$/, '')
}

const NO_ANSWER = "We couldn't reach the server. Check your connection and try again."
const BAD_ANSWER = "The server didn't answer properly. Try again in a minute."

function isApiErrorBody(body: unknown): body is { error: string; message: string } {
  return (
    typeof body === 'object' &&
    body !== null &&
    typeof (body as { error?: unknown }).error === 'string' &&
    typeof (body as { message?: unknown }).message === 'string'
  )
}

async function request<T>(path: string, init?: RequestInit, { timeoutMs }: Options = {}): Promise<T> {
  let response: Response
  // A time-out gives up on a held request (a sleeping server is held by Azure's ingress for minutes)
  const abort = timeoutMs === undefined ? undefined : new AbortController()
  const timer = abort && setTimeout(() => abort.abort(), timeoutMs)
  try {
    response = await fetch(apiBase() + path, abort ? { ...init, signal: abort.signal } : init)
  } catch {
    throw new ApiError(0, 'network', NO_ANSWER)
  } finally {
    clearTimeout(timer)
  }
  let body: unknown
  try {
    body = await response.json()
  } catch {
    throw new ApiError(response.status, 'network', BAD_ANSWER)
  }
  if (!response.ok) {
    if (isApiErrorBody(body)) throw new ApiError(response.status, body.error, body.message)
    throw new ApiError(response.status, 'network', BAD_ANSWER)
  }
  return body as T
}

export function apiGet<T>(path: string, params?: Params, options?: Options): Promise<T> {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined) query.set(key, String(value))
  }
  const search = query.toString()
  return request<T>(search ? `${path}?${search}` : path, undefined, options)
}

export function apiPost<T>(path: string, body?: FormData): Promise<T> {
  return request<T>(path, { method: 'POST', body })
}
