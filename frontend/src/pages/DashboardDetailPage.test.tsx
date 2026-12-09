import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { DashboardDetailPage } from '@/pages/DashboardDetailPage'
import { ApiError } from '@/services/api'
import { runAnalysis } from '@/services/analysisService'
import * as dashboardService from '@/services/dashboardService'
import { useDashboardStore } from '@/store/dashboardStore'
import { buildAnalysisResponse } from '@/test/fixtures'
import type { DashboardDetail, DashboardWidget } from '@/types/api'

vi.mock('@/services/analysisService', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/analysisService')>()),
  runAnalysis: vi.fn(),
}))

vi.mock('@/services/dashboardService', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/dashboardService')>()),
  getDashboard: vi.fn(),
  removeWidget: vi.fn(),
}))

const run = vi.mocked(runAnalysis)
const getDashboardApi = vi.mocked(dashboardService.getDashboard)
const removeWidgetApi = vi.mocked(dashboardService.removeWidget)

function widget(overrides: Partial<DashboardWidget> = {}): DashboardWidget {
  return {
    id: 1,
    position: 0,
    title: 'Revenue',
    question: 'Total revenue',
    created_at: '2026-10-18T00:00:00Z',
    ...overrides,
  }
}

function detail(overrides: Partial<DashboardDetail> = {}): DashboardDetail {
  return {
    id: 1,
    name: 'Sales overview',
    created_at: '2026-10-18T00:00:00Z',
    updated_at: '2026-10-18T00:00:00Z',
    widgets: [],
    ...overrides,
  }
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/dashboards/:id" element={<DashboardDetailPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  useDashboardStore.getState().reset()
  run.mockReset()
  getDashboardApi.mockReset()
  removeWidgetApi.mockReset()
})

describe('DashboardDetailPage', () => {
  it('loads the dashboard and renders each widget through AnalysisResultView', async () => {
    getDashboardApi.mockResolvedValue(
      detail({ widgets: [widget({ id: 1, question: 'Q1' }), widget({ id: 2, question: 'Q2' })] }),
    )
    run.mockResolvedValue(buildAnalysisResponse())
    renderAt('/dashboards/1')

    expect(await screen.findByRole('heading', { name: 'Sales overview' })).toBeInTheDocument()
    expect(run).toHaveBeenCalledWith('Q1', expect.anything())
    expect(run).toHaveBeenCalledWith('Q2', expect.anything())
    expect(await screen.findAllByText(/SUM/)).toHaveLength(2) // one summary per widget
  })

  it('shows a loading state before the dashboard arrives', () => {
    getDashboardApi.mockReturnValue(new Promise(() => {})) // never resolves
    renderAt('/dashboards/1')

    expect(screen.getByLabelText('Loading dashboard')).toBeInTheDocument()
  })

  it('shows "no widgets yet" for an empty dashboard', async () => {
    getDashboardApi.mockResolvedValue(detail({ widgets: [] }))
    renderAt('/dashboards/1')

    expect(await screen.findByText(/no insights saved yet/i)).toBeInTheDocument()
    expect(run).not.toHaveBeenCalled()
  })

  it('shows an API error for an unknown dashboard id', async () => {
    getDashboardApi.mockRejectedValue(new ApiError(404, 'not_found', 'Dashboard 1 does not exist.'))
    renderAt('/dashboards/1')

    expect(await screen.findByRole('alert')).toHaveTextContent('Dashboard 1 does not exist.')
  })

  it('handles a non-numeric id in the URL without calling the API', async () => {
    renderAt('/dashboards/not-a-number')

    expect(await screen.findByText(/no dashboard with that address/i)).toBeInTheDocument()
    expect(getDashboardApi).not.toHaveBeenCalled()
  })

  it("keeps one widget's failure independent of another widget's success", async () => {
    getDashboardApi.mockResolvedValue(
      detail({ widgets: [widget({ id: 1, question: 'Q1' }), widget({ id: 2, question: 'Q2' })] }),
    )
    run.mockImplementation((question) =>
      question === 'Q1'
        ? Promise.reject(new ApiError(500, 'internal_error', 'boom'))
        : Promise.resolve(buildAnalysisResponse()),
    )
    renderAt('/dashboards/1')

    await screen.findByText('boom')
    expect(await screen.findAllByText(/SUM/)).toHaveLength(1) // widget 2 still rendered its result
  })

  it('retries only the failed widget, leaving the other widget untouched', async () => {
    getDashboardApi.mockResolvedValue(
      detail({ widgets: [widget({ id: 1, question: 'Q1' }), widget({ id: 2, question: 'Q2' })] }),
    )
    let q1Calls = 0
    run.mockImplementation((question) => {
      if (question === 'Q1') {
        q1Calls += 1
        return q1Calls === 1
          ? Promise.reject(new ApiError(500, 'internal_error', 'boom'))
          : Promise.resolve(buildAnalysisResponse())
      }
      return Promise.resolve(buildAnalysisResponse())
    })
    const user = userEvent.setup()
    renderAt('/dashboards/1')

    await screen.findByText('boom')
    expect(await screen.findAllByText(/SUM/)).toHaveLength(1) // only widget 2 succeeded so far
    const runCountBeforeRetry = run.mock.calls.length

    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findAllByText(/SUM/)).toHaveLength(2) // widget 1 now succeeded too
    expect(screen.queryByText('boom')).not.toBeInTheDocument()
    // Exactly one more call was made (the retried widget), not a re-run of widget 2.
    expect(run.mock.calls.length).toBe(runCountBeforeRetry + 1)
    expect(run.mock.calls[run.mock.calls.length - 1]?.[0]).toBe('Q1')
  })

  it('provides a link back to the dashboard list', async () => {
    getDashboardApi.mockResolvedValue(detail({ widgets: [] }))
    renderAt('/dashboards/1')

    await screen.findByRole('heading', { name: 'Sales overview' })
    expect(screen.getByRole('link', { name: 'Back to dashboards' })).toHaveAttribute(
      'href',
      '/dashboards',
    )
  })

  it('removes a widget', async () => {
    getDashboardApi.mockResolvedValue(detail({ widgets: [widget({ id: 1, question: 'Q1' })] }))
    run.mockResolvedValue(buildAnalysisResponse())
    removeWidgetApi.mockResolvedValue(undefined)
    const user = userEvent.setup()
    renderAt('/dashboards/1')

    await screen.findByText(/SUM/)
    await user.click(screen.getByRole('button', { name: 'Remove Revenue' }))

    expect(removeWidgetApi).toHaveBeenCalledWith(1, 1)
    expect(screen.queryByText(/SUM/)).not.toBeInTheDocument()
  })
})
