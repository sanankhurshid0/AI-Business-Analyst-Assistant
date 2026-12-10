import type { ApiErrorBody } from '@/types/api'

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''

/** An error returned by the backend, or a failure to reach it (status 0). */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly requestId: string | null

  constructor(status: number, code: string, message: string, requestId: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.requestId = requestId
  }
}

export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error
  const message = error instanceof Error ? error.message : 'Something went wrong.'
  return new ApiError(0, 'unknown_error', message)
}

type QueryParams = Record<string, string | number | boolean | undefined>

function buildQuery(params?: QueryParams): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined) search.set(key, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

async function parseError(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as Partial<ApiErrorBody>
    if (body.error) {
      return new ApiError(
        response.status,
        body.error.code,
        body.error.message,
        body.error.request_id ?? null,
      )
    }
  } catch {
    // The body was not JSON; fall through to a generic error.
  }
  return new ApiError(response.status, 'http_error', `Request failed (${response.status}).`)
}

/** GET a JSON resource from the backend. Aborts are re-thrown untouched. */
export async function apiGet<T>(
  path: string,
  params?: QueryParams,
  signal?: AbortSignal,
): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}${buildQuery(params)}`, {
      signal,
      headers: { Accept: 'application/json' },
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'network_error', 'Cannot reach the backend. Is it running?')
  }
  if (!response.ok) throw await parseError(response)
  return (await response.json()) as T
}

/** POST a JSON body to the backend and parse the JSON response. Aborts are re-thrown untouched. */
export async function apiPost<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method: 'POST',
      signal,
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'network_error', 'Cannot reach the backend. Is it running?')
  }
  if (!response.ok) throw await parseError(response)
  return (await response.json()) as T
}

/** POST multipart form data and parse the JSON response. */
export async function apiUpload<T>(
  path: string,
  body: FormData,
  signal?: AbortSignal,
): Promise<T> {
  let response: Response

  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method: 'POST',
      signal,
      headers: { Accept: 'application/json' },
      body,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'network_error', 'Cannot reach the backend. Is it running?')
  }

  if (!response.ok) throw await parseError(response)
  return (await response.json()) as T
}

/** PATCH a JSON body to the backend and parse the JSON response. Aborts are re-thrown untouched. */
export async function apiPatch<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method: 'PATCH',
      signal,
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'network_error', 'Cannot reach the backend. Is it running?')
  }
  if (!response.ok) throw await parseError(response)
  return (await response.json()) as T
}

/**
 * DELETE a resource. The backend returns `204 No Content` (no body) on success
 * (see `backend/api/dashboards.py`), so this resolves to `void` rather than
 * parsing a response body. Aborts are re-thrown untouched.
 */
export async function apiDelete(path: string, signal?: AbortSignal): Promise<void> {
  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method: 'DELETE',
      signal,
      headers: { Accept: 'application/json' },
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'network_error', 'Cannot reach the backend. Is it running?')
  }
  if (!response.ok) throw await parseError(response)
}
