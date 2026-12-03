import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiDelete, apiGet, apiPatch, toApiError } from '@/services/api'

function stubFetch(response: Response): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn(() => Promise.resolve(response))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function stubFetchFailure(error: unknown): void {
  vi.stubGlobal(
    'fetch',
    vi.fn(() => Promise.reject(error)),
  )
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('apiGet', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('returns the parsed JSON body', async () => {
    stubFetch(json({ status: 'ok' }))

    await expect(apiGet('/health')).resolves.toEqual({ status: 'ok' })
  })

  it('sends query parameters and skips undefined ones', async () => {
    const fetchMock = stubFetch(json({}))

    await apiGet('/api/v1/schema', { refresh: true, limit: 5, skipped: undefined })

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/schema?refresh=true&limit=5',
      expect.objectContaining({ headers: { Accept: 'application/json' } }),
    )
  })

  it('turns the backend error envelope into an ApiError', async () => {
    stubFetch(
      json(
        {
          error: { code: 'not_found', message: "Table 'nope' does not exist.", request_id: 'abc' },
        },
        404,
      ),
    )

    const error = await apiGet('/api/v1/schema/tables/nope').catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 404,
      code: 'not_found',
      message: "Table 'nope' does not exist.",
      requestId: 'abc',
    })
  })

  it('falls back to a generic error when the body is not the envelope', async () => {
    stubFetch(new Response('<html>Bad gateway</html>', { status: 502 }))

    await expect(apiGet('/health')).rejects.toMatchObject({
      status: 502,
      code: 'http_error',
      message: 'Request failed (502).',
    })
  })

  it('reports an unreachable backend', async () => {
    stubFetchFailure(new TypeError('Failed to fetch'))

    await expect(apiGet('/health')).rejects.toMatchObject({
      status: 0,
      code: 'network_error',
      message: 'Cannot reach the backend. Is it running?',
    })
  })

  it('re-throws aborts untouched', async () => {
    const abort = new DOMException('Aborted', 'AbortError')
    stubFetchFailure(abort)

    await expect(apiGet('/health')).rejects.toBe(abort)
  })
})

describe('apiPatch', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('sends a PATCH with the JSON body and returns the parsed response', async () => {
    const fetchMock = stubFetch(json({ name: 'New name' }))

    await expect(apiPatch('/api/v1/dashboards/1', { name: 'New name' })).resolves.toEqual({
      name: 'New name',
    })

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/dashboards/1',
      expect.objectContaining({ method: 'PATCH', body: JSON.stringify({ name: 'New name' }) }),
    )
  })

  it('turns the backend error envelope into an ApiError', async () => {
    stubFetch(json({ error: { code: 'not_found', message: 'Dashboard 1 does not exist.' } }, 404))

    await expect(apiPatch('/api/v1/dashboards/1', { name: 'x' })).rejects.toMatchObject({
      status: 404,
      code: 'not_found',
    })
  })

  it('reports an unreachable backend', async () => {
    stubFetchFailure(new TypeError('Failed to fetch'))

    await expect(apiPatch('/api/v1/dashboards/1', {})).rejects.toMatchObject({
      status: 0,
      code: 'network_error',
    })
  })
})

describe('apiDelete', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('sends a DELETE and resolves to undefined on 204 No Content', async () => {
    const fetchMock = stubFetch(new Response(null, { status: 204 }))

    await expect(apiDelete('/api/v1/dashboards/1')).resolves.toBeUndefined()

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/dashboards/1',
      expect.objectContaining({ method: 'DELETE' }),
    )
  })

  it('turns the backend error envelope into an ApiError', async () => {
    stubFetch(json({ error: { code: 'not_found', message: 'Dashboard 1 does not exist.' } }, 404))

    await expect(apiDelete('/api/v1/dashboards/1')).rejects.toMatchObject({
      status: 404,
      code: 'not_found',
    })
  })

  it('re-throws aborts untouched', async () => {
    const abort = new DOMException('Aborted', 'AbortError')
    stubFetchFailure(abort)

    await expect(apiDelete('/api/v1/dashboards/1')).rejects.toBe(abort)
  })
})

describe('toApiError', () => {
  it('keeps ApiError instances and wraps everything else', () => {
    const original = new ApiError(500, 'internal_error', 'boom')

    expect(toApiError(original)).toBe(original)
    expect(toApiError(new Error('oops'))).toMatchObject({ code: 'unknown_error', message: 'oops' })
    expect(toApiError('text')).toMatchObject({ message: 'Something went wrong.' })
  })
})
