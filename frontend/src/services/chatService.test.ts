import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/services/api'
import { askAssistant } from '@/services/chatService'

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('askAssistant', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('posts the question and turns the proposal into a reply with its SQL', async () => {
    const fetchMock = vi.fn(() =>
      Promise.resolve(
        jsonResponse({
          question: 'Revenue by month',
          query_spec: {
            metric: 'revenue',
            dimensions: ['month'],
            filters: [],
            time_range: null,
            question_type: 'trend',
            assumptions: [],
          },
          sql: 'SELECT 1',
          assumptions: ['Assumed all regions'],
          explanation: 'Monthly revenue.',
          dialect: 'sqlite',
          provider: 'gemini',
          model: 'gemini-2.5-flash',
          intent_latency_ms: 1,
          sql_latency_ms: 1,
          total_latency_ms: 2,
        }),
      ),
    )
    vi.stubGlobal('fetch', fetchMock)

    const reply = await askAssistant('Revenue by month')

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/v1/sql/generate',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ question: 'Revenue by month' }),
      }),
    )
    expect(reply.sql).toBe('SELECT 1')
    expect(reply.content).toContain('Monthly revenue.')
    expect(reply.content).toContain('not been run yet')
    expect(reply.content).toContain('- Assumed all regions')
  })

  it('omits the assumptions section when there are none', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve(
          jsonResponse({
            question: 'q',
            query_spec: {
              metric: 'revenue',
              dimensions: [],
              filters: [],
              time_range: null,
              question_type: 'lookup',
              assumptions: [],
            },
            sql: 'SELECT 1',
            assumptions: [],
            explanation: 'One number.',
            dialect: 'sqlite',
            provider: 'gemini',
            model: 'm',
            intent_latency_ms: 1,
            sql_latency_ms: 1,
            total_latency_ms: 2,
          }),
        ),
      ),
    )

    const reply = await askAssistant('q')

    expect(reply.content).not.toContain('Assumptions')
  })

  it('surfaces the backend error as an ApiError', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve(
          jsonResponse(
            { error: { code: 'llm_not_configured', message: 'GEMINI_API_KEY is not set.' } },
            503,
          ),
        ),
      ),
    )

    await expect(askAssistant('q')).rejects.toMatchObject({
      message: 'GEMINI_API_KEY is not set.',
    })
    await expect(askAssistant('q')).rejects.toBeInstanceOf(ApiError)
  })
})
