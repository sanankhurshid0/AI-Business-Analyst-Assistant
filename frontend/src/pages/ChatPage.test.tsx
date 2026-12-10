
import { render, screen, within, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { EXAMPLE_QUESTIONS } from '@/lib/exampleQuestions'
import { ChatPage } from '@/pages/ChatPage'
import { runAnalysis } from '@/services/analysisService'
import * as dashboardService from '@/services/dashboardService'
import * as databaseService from '@/services/databaseService'
import { useChatStore } from '@/store/chatStore'
import { useDashboardStore } from '@/store/dashboardStore'
import { buildAnalysisResponse } from '@/test/fixtures'

vi.mock('@/services/analysisService', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/analysisService')>()),
  runAnalysis: vi.fn(),
}))

vi.mock('@/services/dashboardService', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/dashboardService')>()),
  listDashboards: vi.fn(),
  addWidget: vi.fn(),
}))

vi.mock('@/services/databaseService', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/databaseService')>()),
  getDatabases: vi.fn(),
}))

const run = vi.mocked(runAnalysis)
const listDashboardsApi = vi.mocked(dashboardService.listDashboards)
const addWidgetApi = vi.mocked(dashboardService.addWidget)
const getDatabasesApi = vi.mocked(databaseService.getDatabases)

const uploadedDatabase = {
  connection_id: 'uploaded-db-123',
  name: 'Uploaded customers',
  dialect: 'sqlite',
}

function renderPage() {
  return render(
    <MemoryRouter>
      <ChatPage />
    </MemoryRouter>,
  )
}

describe('ChatPage', () => {
  beforeEach(() => {
    useChatStore.getState().reset()
    useDashboardStore.getState().reset()
    run.mockReset()
    listDashboardsApi.mockReset()
    addWidgetApi.mockReset()
    getDatabasesApi.mockReset()

    getDatabasesApi.mockResolvedValue([])

    run.mockResolvedValue(
      buildAnalysisResponse({
        queries: [
          {
            purpose: 'primary',
            question: 'q',
            sql: 'SELECT 1 AS answer',
            result: {
              columns: ['answer'],
              rows: [{ answer: 42 }],
              row_count: 1,
              truncated: false,
              elapsed_ms: 1,
            },
            attempts: 1,
            retries: [],
          },
        ],
      }),
    )
  })

  it('shows starter questions on an empty chat', () => {
    renderPage()

    for (const question of EXAMPLE_QUESTIONS) {
      expect(screen.getByRole('button', { name: question })).toBeInTheDocument()
    }
    expect(screen.getByRole('button', { name: /new chat/i })).toBeDisabled()
  })

  it('loads uploaded databases and shows the default database initially', async () => {
    getDatabasesApi.mockResolvedValue([uploadedDatabase])
    renderPage()

    const selector = screen.getByRole('combobox', { name: 'Select database' })

    await waitFor(() => {
      expect(within(selector).getByRole('option', { name: /Uploaded customers/ })).toBeInTheDocument()
    })

    expect(selector).toHaveValue('')
    expect(within(selector).getByRole('option', { name: 'Default database' })).toBeInTheDocument()
  })

  it('sends a starter question when it is clicked', async () => {
    renderPage()

    await userEvent.click(screen.getByRole('button', { name: EXAMPLE_QUESTIONS[0] as string }))

    expect(run).toHaveBeenCalledWith(EXAMPLE_QUESTIONS[0], undefined, undefined)
    expect(await screen.findByText(/SUM/)).toBeInTheDocument()
  })

  it('sends the selected database ID with a starter question', async () => {
    getDatabasesApi.mockResolvedValue([uploadedDatabase])
    const user = userEvent.setup()
    renderPage()

    const selector = await screen.findByRole('combobox', { name: 'Select database' })
    await user.selectOptions(selector, 'uploaded-db-123')
    await user.click(screen.getByRole('button', { name: EXAMPLE_QUESTIONS[0] as string }))

    expect(run).toHaveBeenCalledWith(
      EXAMPLE_QUESTIONS[0],
      undefined,
      'uploaded-db-123',
    )
  })

  it('sends on Enter, clears the box, and renders the answer plus a SQL preview', async () => {
    const user = userEvent.setup()
    renderPage()
    const box = screen.getByLabelText('Ask a business question')

    await user.type(box, 'Top customers{Enter}')

    expect(run).toHaveBeenCalledWith('Top customers', undefined, undefined)
    expect(box).toHaveValue('')
    const log = screen.getByRole('log')
    expect(within(log).getByText('Top customers')).toBeInTheDocument()
    expect(await within(log).findByText(/SUM/)).toBeInTheDocument()
    expect(within(log).getByRole('button', { name: 'Show SQL' })).toBeInTheDocument()
  })

  it('passes the selected database ID when sending a typed question', async () => {
    getDatabasesApi.mockResolvedValue([uploadedDatabase])
    const user = userEvent.setup()
    renderPage()

    await user.selectOptions(
      await screen.findByRole('combobox', { name: 'Select database' }),
      'uploaded-db-123',
    )

    await user.type(screen.getByLabelText('Ask a business question'), 'Top customers{Enter}')

    expect(run).toHaveBeenCalledWith('Top customers', undefined, 'uploaded-db-123')
  })

  it('renders a results table and a chart for the answer', async () => {
    const user = userEvent.setup()
    renderPage()

    await user.type(screen.getByLabelText('Ask a business question'), 'Total revenue{Enter}')

    const log = screen.getByRole('log')
    expect(await within(log).findByText('answer')).toBeInTheDocument()
    expect(within(log).getByText('42')).toBeInTheDocument()
    expect(within(log).getByRole('img', { name: 'sum of revenue' })).toBeInTheDocument()
  })

  it('shows a loading state while the request is in flight, then the answer', async () => {
    let resolveRequest: (value: ReturnType<typeof buildAnalysisResponse>) => void = () => {}
    run.mockReturnValue(new Promise((resolve) => (resolveRequest = resolve)))
    const user = userEvent.setup()
    renderPage()

    await user.type(screen.getByLabelText('Ask a business question'), 'Total revenue{Enter}')

    expect(screen.getByText('Your analyst is thinking...')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()

    resolveRequest(buildAnalysisResponse())
    await screen.findByText(/sum/i)

    expect(screen.queryByText('Thinking…')).not.toBeInTheDocument()
  })

  it('keeps Shift+Enter for new lines and ignores empty messages', async () => {
    const user = userEvent.setup()
    renderPage()
    const box = screen.getByLabelText('Ask a business question')

    await user.type(box, 'line one{Shift>}{Enter}{/Shift}line two')
    expect(box).toHaveValue('line one\nline two')
    expect(run).not.toHaveBeenCalled()

    await user.clear(box)
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
  })

  it('shows a notice when the assistant is unavailable, and New chat clears it', async () => {
    run.mockRejectedValue(new Error('The assistant is not connected yet.'))
    const user = userEvent.setup()
    renderPage()

    await user.type(screen.getByLabelText('Ask a business question'), 'Hello{Enter}')

    expect(await screen.findByText('The assistant is not connected yet.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /new chat/i }))
    expect(screen.getByText(/your business data, understood/i)).toBeInTheDocument()
  })

  it('does not render raw HTML from the assistant', async () => {
    run.mockResolvedValue(
      buildAnalysisResponse({
        analysis: {
          kind: 'unsupported',
          kpi: null,
          trend: null,
          outliers: null,
          comparison: null,
          root_cause: null,
        },
        chart: null,
        queries: [
          {
            purpose: 'primary',
            question: 'q',
            sql: 'SELECT 1',
            result: { columns: [], rows: [], row_count: 0, truncated: false, elapsed_ms: 1 },
            attempts: 1,
            retries: [],
          },
        ],
        limitations: ['Hi <img src=x alt="bad"> there'],
      }),
    )
    const user = userEvent.setup()
    renderPage()

    await user.type(screen.getByLabelText('Ask a business question'), 'x{Enter}')

    await screen.findByText(/Hi/)
    expect(document.querySelector('img')).toBeNull()
  })

  it('shows "no chart" and no fabricated rows for an unsupported question', async () => {
    run.mockResolvedValue(
      buildAnalysisResponse({
        analysis: {
          kind: 'unsupported',
          kpi: null,
          trend: null,
          outliers: null,
          comparison: null,
          root_cause: null,
        },
        chart: null,
        queries: [
          {
            purpose: 'primary',
            question: 'q',
            sql: 'SELECT 1',
            result: { columns: [], rows: [], row_count: 0, truncated: false, elapsed_ms: 1 },
            attempts: 1,
            retries: [],
          },
        ],
        limitations: ["No deterministic analyzer is available yet for question_type='other'."],
      }),
    )
    const user = userEvent.setup()
    renderPage()

    await user.type(screen.getByLabelText('Ask a business question'), 'Tell me about sales{Enter}')

    const log = screen.getByRole('log')
    expect(await within(log).findByText(/no deterministic analyzer/i)).toBeInTheDocument()
    expect(within(log).queryByRole('img')).not.toBeInTheDocument()
    expect(within(log).getByText(/the query returned no rows/i)).toBeInTheDocument()
  })

  it('shows "Add to dashboard" on a supported analysis answer', async () => {
    const user = userEvent.setup()
    renderPage()

    await user.type(screen.getByLabelText('Ask a business question'), 'Total revenue{Enter}')

    expect(await screen.findByRole('button', { name: /add to dashboard/i })).toBeInTheDocument()
  })

  it('does not show "Add to dashboard" for an unsupported analysis answer', async () => {
    run.mockResolvedValue(
      buildAnalysisResponse({
        analysis: {
          kind: 'unsupported',
          kpi: null,
          trend: null,
          outliers: null,
          comparison: null,
          root_cause: null,
        },
        chart: null,
        queries: [
          {
            purpose: 'primary',
            question: 'q',
            sql: 'SELECT 1',
            result: { columns: [], rows: [], row_count: 0, truncated: false, elapsed_ms: 1 },
            attempts: 1,
            retries: [],
          },
        ],
        limitations: ["No deterministic analyzer is available yet for question_type='other'."],
      }),
    )
    const user = userEvent.setup()
    renderPage()

    await user.type(screen.getByLabelText('Ask a business question'), 'Tell me about sales{Enter}')

    await screen.findByText(/no deterministic analyzer/i)
    expect(screen.queryByRole('button', { name: /add to dashboard/i })).not.toBeInTheDocument()
  })

  it('does not show "Add to dashboard" on a system notice', async () => {
    run.mockRejectedValue(new Error('The assistant is not connected yet.'))
    const user = userEvent.setup()
    renderPage()

    await user.type(screen.getByLabelText('Ask a business question'), 'Hello{Enter}')

    await screen.findByText('The assistant is not connected yet.')
    expect(screen.queryByRole('button', { name: /add to dashboard/i })).not.toBeInTheDocument()
  })

  it('opens the Add to dashboard dialog with the saved question prefilled, and saves it end to end', async () => {
    run.mockResolvedValue(buildAnalysisResponse({ question: 'Total revenue' }))
    listDashboardsApi.mockResolvedValue([
      {
        id: 1,
        name: 'Sales overview',
        widget_count: 0,
        created_at: '2026-10-01T00:00:00Z',
        updated_at: '2026-10-01T00:00:00Z',
      },
    ])
    addWidgetApi.mockResolvedValue({
      id: 7,
      position: 0,
      title: 'Total revenue',
      question: 'Total revenue',
      created_at: '2026-10-19T00:00:00Z',
    })
    const user = userEvent.setup()
    renderPage()

    await user.type(screen.getByLabelText('Ask a business question'), 'Total revenue{Enter}')
    await user.click(await screen.findByRole('button', { name: /add to dashboard/i }))

    const dialog = await screen.findByRole('dialog', { name: /add to dashboard/i })
    expect(within(dialog).getByLabelText('Widget title')).toHaveValue('Total revenue')

    await user.click(await within(dialog).findByRole('radio', { name: 'Sales overview' }))
    await user.click(within(dialog).getByRole('button', { name: 'Save to dashboard' }))

    expect(addWidgetApi).toHaveBeenCalledWith(1, {
      title: 'Total revenue',
      question: 'Total revenue',
    })
    expect(await within(dialog).findByText(/added to/i)).toBeInTheDocument()
  })

  it('closes the Add to dashboard dialog on Cancel without affecting the chat', async () => {
    listDashboardsApi.mockResolvedValue([])
    const user = userEvent.setup()
    renderPage()

    await user.type(screen.getByLabelText('Ask a business question'), 'Total revenue{Enter}')
    await user.click(await screen.findByRole('button', { name: /add to dashboard/i }))
    await screen.findByRole('dialog', { name: /add to dashboard/i })

    await user.click(screen.getByRole('button', { name: 'Cancel' }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /add to dashboard/i })).toBeInTheDocument()
    expect(addWidgetApi).not.toHaveBeenCalled()
  })
})
