import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/services/api'
import { runAnalysis } from '@/services/analysisService'
import { buildAnalysisResponse } from '@/test/fixtures'

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('runAnalysis', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('posts the question to /api/v1/analysis/execute and returns the parsed response', async () => {
    const body = buildAnalysisResponse()
    const fetchMock = vi.fn(() => Promise.resolve(jsonResponse(body)))
    vi.stubGlobal('fetch', fetchMock)

    const response = await runAnalysis('Total revenue?')

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/analysis/execute',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ question: 'Total revenue?' }),
      }),
    )
    expect(response).toEqual(body)
  })

  it('surfaces a backend error as an ApiError', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve(
          jsonResponse(
            { error: { code: 'analysis_insufficient_data', message: 'No usable rows.' } },
            400,
          ),
        ),
      ),
    )

    await expect(runAnalysis('q')).rejects.toMatchObject({ message: 'No usable rows.' })
    await expect(runAnalysis('q')).rejects.toBeInstanceOf(ApiError)
  })

  it('passes an AbortSignal through to fetch', async () => {
    const controller = new AbortController()
    const fetchMock = vi.fn(() => Promise.resolve(jsonResponse(buildAnalysisResponse())))
    vi.stubGlobal('fetch', fetchMock)

    await runAnalysis('q', controller.signal)

    expect(fetchMock).toHaveBeenCalledWith(
      expect.anything(),
      expect.objectContaining({ signal: controller.signal }),
    )
  })
})
