import { beforeEach, describe, expect, it, vi } from 'vitest'
import { runAnalysis } from '@/services/analysisService'
import { useChatStore } from '@/store/chatStore'
import { buildAnalysisResponse } from '@/test/fixtures'

vi.mock('@/services/analysisService', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/analysisService')>()),
  runAnalysis: vi.fn(),
}))

const run = vi.mocked(runAnalysis)

describe('chat store', () => {
  beforeEach(() => {
    useChatStore.getState().reset()
    run.mockReset()
  })

  it('adds the question and the assistant answer with its SQL and analysis', async () => {
    const response = buildAnalysisResponse()
    run.mockResolvedValue(response)

    await useChatStore.getState().send('  Show revenue  ')

    const { messages, isSending } = useChatStore.getState()
    expect(run).toHaveBeenCalledWith('Show revenue', undefined, undefined)
    expect(messages.map((m) => m.role)).toEqual(['user', 'assistant'])
    expect(messages[0]?.content).toBe('Show revenue')
    expect(messages[1]?.content).toContain('revenue')
    expect(messages[1]?.sql).toBe(response.queries[0]?.sql)
    expect(messages[1]?.analysis).toBe(response)
    expect(isSending).toBe(false)
  })

  it('shows failures as a system notice', async () => {
    run.mockRejectedValue(new Error('Not connected yet.'))

    await useChatStore.getState().send('Hello')

    const last = useChatStore.getState().messages.at(-1)
    expect(last).toMatchObject({ role: 'system', content: 'Not connected yet.' })
    expect(useChatStore.getState().isSending).toBe(false)
  })

  it('ignores empty questions', async () => {
    await useChatStore.getState().send('   ')

    expect(run).not.toHaveBeenCalled()
    expect(useChatStore.getState().messages).toEqual([])
  })

  it('ignores a second question while one is in flight', async () => {
    let finish: (value: ReturnType<typeof buildAnalysisResponse>) => void = () => {}
    run.mockReturnValue(new Promise((resolve) => (finish = resolve)))

    const first = useChatStore.getState().send('one')
    await useChatStore.getState().send('two')
    finish(buildAnalysisResponse())
    await first

    expect(run).toHaveBeenCalledTimes(1)
    expect(useChatStore.getState().messages).toHaveLength(2)
  })

  it('gives every message a unique id and reset clears them', async () => {
    run.mockResolvedValue(buildAnalysisResponse())
    await useChatStore.getState().send('a')
    await useChatStore.getState().send('b')

    const ids = useChatStore.getState().messages.map((m) => m.id)
    expect(new Set(ids).size).toBe(4)

    useChatStore.getState().reset()
    expect(useChatStore.getState().messages).toEqual([])
  })

  it('passes the selected database connection ID to analysis', async () => {
  run.mockResolvedValue(buildAnalysisResponse())

  await useChatStore.getState().send('Show revenue', 'uploaded-db-123')

  expect(run).toHaveBeenCalledWith(
    'Show revenue',
    undefined,
    'uploaded-db-123',
  )
  })
   
})
