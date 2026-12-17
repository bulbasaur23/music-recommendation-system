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

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, init)
  } catch {
    throw new ApiError(0, 'network', NO_ANSWER)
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

export function apiGet<T>(path: string, params?: Params): Promise<T> {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined) query.set(key, String(value))
  }
  const search = query.toString()
  return request<T>(search ? `${path}?${search}` : path)
}

export function apiPost<T>(path: string, body?: FormData): Promise<T> {
  return request<T>(path, { method: 'POST', body })
}
