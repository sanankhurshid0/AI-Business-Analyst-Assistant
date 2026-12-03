import { beforeEach, describe, expect, it, vi } from 'vitest'
import { runAnalysis } from '@/services/analysisService'
import { ApiError } from '@/services/api'
import * as dashboardService from '@/services/dashboardService'
import { useDashboardStore } from '@/store/dashboardStore'
import { buildAnalysisResponse } from '@/test/fixtures'
import type { DashboardDetail, DashboardSummary, DashboardWidget } from '@/types/api'

vi.mock('@/services/analysisService', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/analysisService')>()),
  runAnalysis: vi.fn(),
}))

vi.mock('@/services/dashboardService', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/dashboardService')>()),
  listDashboards: vi.fn(),
  createDashboard: vi.fn(),
  getDashboard: vi.fn(),
  renameDashboard: vi.fn(),
  deleteDashboard: vi.fn(),
  addWidget: vi.fn(),
  updateWidget: vi.fn(),
  removeWidget: vi.fn(),
}))

const run = vi.mocked(runAnalysis)
const listDashboardsApi = vi.mocked(dashboardService.listDashboards)
const createDashboardApi = vi.mocked(dashboardService.createDashboard)
const getDashboardApi = vi.mocked(dashboardService.getDashboard)
const renameDashboardApi = vi.mocked(dashboardService.renameDashboard)
const deleteDashboardApi = vi.mocked(dashboardService.deleteDashboard)
const addWidgetApi = vi.mocked(dashboardService.addWidget)
const updateWidgetApi = vi.mocked(dashboardService.updateWidget)
const removeWidgetApi = vi.mocked(dashboardService.removeWidget)

function summary(overrides: Partial<DashboardSummary> = {}): DashboardSummary {
  return {
    id: 1,
    name: 'Sales overview',
    widget_count: 0,
    created_at: '2026-10-18T00:00:00Z',
    updated_at: '2026-10-18T00:00:00Z',
    ...overrides,
  }
}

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
  return { ...summary(), widgets: [], ...overrides }
}

/** A controllable promise, for testing out-of-order resolution. */
function deferred<T>(): {
  promise: Promise<T>
  resolve: (value: T) => void
  reject: (e: unknown) => void
} {
  let resolve: (value: T) => void = () => {}
  let reject: (e: unknown) => void = () => {}
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

beforeEach(() => {
  useDashboardStore.getState().reset()
  run.mockReset()
  listDashboardsApi.mockReset()
  createDashboardApi.mockReset()
  getDashboardApi.mockReset()
  renameDashboardApi.mockReset()
  deleteDashboardApi.mockReset()
  addWidgetApi.mockReset()
  updateWidgetApi.mockReset()
  removeWidgetApi.mockReset()
})

describe('loadDashboards', () => {
  it('loads the dashboard list', async () => {
    listDashboardsApi.mockResolvedValue([summary()])

    await useDashboardStore.getState().loadDashboards()

    expect(useDashboardStore.getState().dashboards).toEqual([summary()])
    expect(useDashboardStore.getState().dashboardsLoading).toBe(false)
    expect(useDashboardStore.getState().dashboardsError).toBeUndefined()
  })

  it('handles an empty dashboard list', async () => {
    listDashboardsApi.mockResolvedValue([])

    await useDashboardStore.getState().loadDashboards()

    expect(useDashboardStore.getState().dashboards).toEqual([])
  })

  it('records an API error', async () => {
    listDashboardsApi.mockRejectedValue(new ApiError(500, 'internal_error', 'boom'))

    await useDashboardStore.getState().loadDashboards()

    expect(useDashboardStore.getState().dashboardsError).toMatchObject({ code: 'internal_error' })
    expect(useDashboardStore.getState().dashboardsLoading).toBe(false)
  })
})

describe('createDashboard / renameDashboard / deleteDashboard', () => {
  it('appends the created dashboard to the list', async () => {
    createDashboardApi.mockResolvedValue(summary({ id: 2, name: 'New' }))

    const created = await useDashboardStore.getState().createDashboard('New')

    expect(created).toEqual(summary({ id: 2, name: 'New' }))
    expect(useDashboardStore.getState().dashboards).toEqual([summary({ id: 2, name: 'New' })])
  })

  it('records an error and returns undefined when creation fails', async () => {
    createDashboardApi.mockRejectedValue(new ApiError(400, 'bad_request', 'too many'))

    const created = await useDashboardStore.getState().createDashboard('New')

    expect(created).toBeUndefined()
    expect(useDashboardStore.getState().dashboardsError).toMatchObject({ code: 'bad_request' })
  })

  it('renames a dashboard in the list and in currentDashboard', async () => {
    useDashboardStore.setState({
      dashboards: [summary()],
      currentDashboard: detail(),
    })
    renameDashboardApi.mockResolvedValue(summary({ name: 'Renamed' }))

    await useDashboardStore.getState().renameDashboard(1, 'Renamed')

    expect(useDashboardStore.getState().dashboards[0]?.name).toBe('Renamed')
    expect(useDashboardStore.getState().currentDashboard?.name).toBe('Renamed')
  })

  it('does not touch currentDashboard when renaming a different dashboard', async () => {
    useDashboardStore.setState({ currentDashboard: detail({ id: 9 }) })
    renameDashboardApi.mockResolvedValue(summary({ name: 'Renamed' }))

    await useDashboardStore.getState().renameDashboard(1, 'Renamed')

    expect(useDashboardStore.getState().currentDashboard?.id).toBe(9)
    expect(useDashboardStore.getState().currentDashboard?.name).toBe(detail({ id: 9 }).name)
  })

  it('removes a deleted dashboard from the list and clears currentDashboard/widget state', async () => {
    useDashboardStore.setState({
      dashboards: [summary()],
      currentDashboard: detail({ widgets: [widget()] }),
      widgetAnalyses: { 1: { status: 'success', response: buildAnalysisResponse() } },
    })
    deleteDashboardApi.mockResolvedValue(undefined)

    await useDashboardStore.getState().deleteDashboard(1)

    expect(useDashboardStore.getState().dashboards).toEqual([])
    expect(useDashboardStore.getState().currentDashboard).toBeUndefined()
    expect(useDashboardStore.getState().widgetAnalyses).toEqual({})
  })

  it('leaves currentDashboard alone when deleting a different dashboard', async () => {
    useDashboardStore.setState({
      dashboards: [summary(), summary({ id: 2 })],
      currentDashboard: detail({ id: 2 }),
    })
    deleteDashboardApi.mockResolvedValue(undefined)

    await useDashboardStore.getState().deleteDashboard(1)

    expect(useDashboardStore.getState().dashboards).toEqual([summary({ id: 2 })])
    expect(useDashboardStore.getState().currentDashboard?.id).toBe(2)
  })
})

describe('loadDashboard', () => {
  it('loads the dashboard and runs each widget through runAnalysis', async () => {
    const w1 = widget({ id: 1, question: 'Q1' })
    const w2 = widget({ id: 2, question: 'Q2', position: 1 })
    getDashboardApi.mockResolvedValue(detail({ widgets: [w1, w2] }))
    run.mockResolvedValue(buildAnalysisResponse())

    await useDashboardStore.getState().loadDashboard(1)
    await vi.waitFor(() => {
      expect(useDashboardStore.getState().widgetAnalyses[1]?.status).toBe('success')
      expect(useDashboardStore.getState().widgetAnalyses[2]?.status).toBe('success')
    })

    expect(run).toHaveBeenCalledWith('Q1', expect.anything())
    expect(run).toHaveBeenCalledWith('Q2', expect.anything())
    expect(useDashboardStore.getState().currentDashboard?.widgets).toEqual([w1, w2])
    expect(useDashboardStore.getState().currentDashboardLoading).toBe(false)
  })

  it('handles an empty dashboard with no widgets', async () => {
    getDashboardApi.mockResolvedValue(detail({ widgets: [] }))

    await useDashboardStore.getState().loadDashboard(1)

    expect(useDashboardStore.getState().currentDashboard?.widgets).toEqual([])
    expect(run).not.toHaveBeenCalled()
  })

  it('records an error when the dashboard itself fails to load', async () => {
    getDashboardApi.mockRejectedValue(new ApiError(404, 'not_found', 'Dashboard 1 does not exist.'))

    await useDashboardStore.getState().loadDashboard(1)

    expect(useDashboardStore.getState().currentDashboardError).toMatchObject({ code: 'not_found' })
    expect(useDashboardStore.getState().currentDashboardLoading).toBe(false)
  })

  it("keeps one widget's failure independent of another widget's success", async () => {
    const w1 = widget({ id: 1, question: 'Q1' })
    const w2 = widget({ id: 2, question: 'Q2', position: 1 })
    getDashboardApi.mockResolvedValue(detail({ widgets: [w1, w2] }))
    run.mockImplementation((question) =>
      question === 'Q1'
        ? Promise.reject(new ApiError(500, 'internal_error', 'boom'))
        : Promise.resolve(buildAnalysisResponse()),
    )

    await useDashboardStore.getState().loadDashboard(1)
    await vi.waitFor(() => {
      expect(useDashboardStore.getState().widgetAnalyses[1]?.status).toBe('error')
      expect(useDashboardStore.getState().widgetAnalyses[2]?.status).toBe('success')
    })

    expect(useDashboardStore.getState().widgetAnalyses[1]?.error).toMatchObject({
      code: 'internal_error',
    })
    expect(useDashboardStore.getState().widgetAnalyses[2]?.response).toBeDefined()
  })

  it('discards a superseded dashboard load: switching dashboards ignores the first response', async () => {
    const first = deferred<DashboardDetail>()
    const second = deferred<DashboardDetail>()
    getDashboardApi.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise)

    const firstLoad = useDashboardStore.getState().loadDashboard(1)
    const secondLoad = useDashboardStore.getState().loadDashboard(2)

    // The first dashboard's widgets resolve *after* the second load has started.
    first.resolve(detail({ id: 1, widgets: [widget({ id: 1, question: 'Q1' })] }))
    await firstLoad
    second.resolve(detail({ id: 2, widgets: [] }))
    await secondLoad

    expect(useDashboardStore.getState().currentDashboard?.id).toBe(2)
    expect(run).not.toHaveBeenCalled()
  })

  it('a stale widget analysis from the previous dashboard never lands in state after switching', async () => {
    const w1 = widget({ id: 1, question: 'Q1' })
    getDashboardApi.mockResolvedValueOnce(detail({ id: 1, widgets: [w1] }))
    const staleRun = deferred<ReturnType<typeof buildAnalysisResponse>>()
    run.mockReturnValueOnce(staleRun.promise)

    await useDashboardStore.getState().loadDashboard(1)
    // widget 1's analysis is now in flight (loading)
    expect(useDashboardStore.getState().widgetAnalyses[1]?.status).toBe('loading')

    getDashboardApi.mockResolvedValueOnce(detail({ id: 2, widgets: [] }))
    await useDashboardStore.getState().loadDashboard(2)

    // The stale widget-1 run resolves only now, after dashboard 2 is current.
    staleRun.resolve(buildAnalysisResponse())
    await vi.waitFor(() => {
      // give any stray microtask a chance to run
    })

    expect(useDashboardStore.getState().widgetAnalyses[1]).toBeUndefined()
    expect(useDashboardStore.getState().currentDashboard?.id).toBe(2)
  })
})

describe('addWidget', () => {
  it('appends the created widget and runs its analysis', async () => {
    useDashboardStore.setState({ currentDashboard: detail({ widgets: [] }) })
    const created = widget({ id: 5, question: 'New question' })
    addWidgetApi.mockResolvedValue(created)
    run.mockResolvedValue(buildAnalysisResponse())

    await useDashboardStore.getState().addWidget(1, 'Revenue', 'New question')
    await vi.waitFor(() => {
      expect(useDashboardStore.getState().widgetAnalyses[5]?.status).toBe('success')
    })

    expect(useDashboardStore.getState().currentDashboard?.widgets).toEqual([created])
    expect(run).toHaveBeenCalledWith('New question', expect.anything())
  })

  it('records an error when the widget limit is hit', async () => {
    useDashboardStore.setState({ currentDashboard: detail({ widgets: [] }) })
    addWidgetApi.mockRejectedValue(new ApiError(400, 'bad_request', 'limit reached'))

    await useDashboardStore.getState().addWidget(1, 'x', 'y')

    expect(useDashboardStore.getState().currentDashboardError).toMatchObject({
      code: 'bad_request',
    })
  })
})

describe('updateWidget', () => {
  it('replaces the widget and keeps the list ordered by position', async () => {
    const w1 = widget({ id: 1, position: 0 })
    const w2 = widget({ id: 2, position: 1, title: 'Other', question: 'Other question' })
    useDashboardStore.setState({ currentDashboard: detail({ widgets: [w1, w2] }) })
    const reordered = { ...w1, position: 2 }
    updateWidgetApi.mockResolvedValue(reordered)

    await useDashboardStore.getState().updateWidget(1, 1, { position: 2 })

    expect(useDashboardStore.getState().currentDashboard?.widgets).toEqual([w2, reordered])
  })

  it('re-runs the analysis when the question changes', async () => {
    const w1 = widget({ id: 1, question: 'Old question' })
    useDashboardStore.setState({ currentDashboard: detail({ widgets: [w1] }) })
    const updated = { ...w1, question: 'New question' }
    updateWidgetApi.mockResolvedValue(updated)
    run.mockResolvedValue(buildAnalysisResponse())

    await useDashboardStore.getState().updateWidget(1, 1, { question: 'New question' })
    await vi.waitFor(() => {
      expect(useDashboardStore.getState().widgetAnalyses[1]?.status).toBe('success')
    })

    expect(run).toHaveBeenCalledWith('New question', expect.anything())
  })

  it('does not re-run the analysis for a title-only or position-only change', async () => {
    const w1 = widget({ id: 1 })
    useDashboardStore.setState({ currentDashboard: detail({ widgets: [w1] }) })
    updateWidgetApi.mockResolvedValue({ ...w1, title: 'Renamed' })

    await useDashboardStore.getState().updateWidget(1, 1, { title: 'Renamed' })

    expect(run).not.toHaveBeenCalled()
  })
})

describe('removeWidget', () => {
  it('removes the widget and its analysis state', async () => {
    const w1 = widget({ id: 1 })
    const w2 = widget({ id: 2, position: 1 })
    useDashboardStore.setState({
      currentDashboard: detail({ widgets: [w1, w2] }),
      widgetAnalyses: {
        1: { status: 'success', response: buildAnalysisResponse() },
        2: { status: 'success', response: buildAnalysisResponse() },
      },
    })
    removeWidgetApi.mockResolvedValue(undefined)

    await useDashboardStore.getState().removeWidget(1, 1)

    expect(useDashboardStore.getState().currentDashboard?.widgets).toEqual([w2])
    expect(useDashboardStore.getState().widgetAnalyses[1]).toBeUndefined()
    expect(useDashboardStore.getState().widgetAnalyses[2]?.status).toBe('success')
  })

  it('discards an in-flight analysis for a removed widget', async () => {
    const w1 = widget({ id: 1, question: 'Q1' })
    useDashboardStore.setState({ currentDashboard: detail({ widgets: [w1] }) })
    const inFlight = deferred<ReturnType<typeof buildAnalysisResponse>>()
    run.mockReturnValueOnce(inFlight.promise)

    void useDashboardStore.getState().runWidgetAnalysis(w1)
    expect(useDashboardStore.getState().widgetAnalyses[1]?.status).toBe('loading')

    removeWidgetApi.mockResolvedValue(undefined)
    await useDashboardStore.getState().removeWidget(1, 1)

    inFlight.resolve(buildAnalysisResponse())
    await vi.waitFor(() => {
      // allow any stray microtask to settle
    })

    expect(useDashboardStore.getState().widgetAnalyses[1]).toBeUndefined()
  })

  it('records an error when removal fails', async () => {
    useDashboardStore.setState({ currentDashboard: detail({ widgets: [widget()] }) })
    removeWidgetApi.mockRejectedValue(new ApiError(404, 'not_found', 'gone'))

    await useDashboardStore.getState().removeWidget(1, 1)

    expect(useDashboardStore.getState().currentDashboardError).toMatchObject({ code: 'not_found' })
  })
})

describe('runWidgetAnalysis', () => {
  it('a second run for the same widget supersedes the first (stale response discarded)', async () => {
    const w = widget({ id: 1, question: 'Q1' })
    const first = deferred<ReturnType<typeof buildAnalysisResponse>>()
    const second = deferred<ReturnType<typeof buildAnalysisResponse>>()
    run.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise)

    const firstRun = useDashboardStore.getState().runWidgetAnalysis(w)
    const secondRun = useDashboardStore.getState().runWidgetAnalysis(w)

    second.resolve(buildAnalysisResponse({ question: 'second' }))
    await secondRun
    first.resolve(buildAnalysisResponse({ question: 'first' }))
    await firstRun

    expect(useDashboardStore.getState().widgetAnalyses[1]?.response?.question).toBe('second')
  })

  it('uses the existing runAnalysis service for the saved question', async () => {
    const w = widget({ id: 1, question: 'Total revenue' })
    run.mockResolvedValue(buildAnalysisResponse())

    await useDashboardStore.getState().runWidgetAnalysis(w)

    expect(run).toHaveBeenCalledTimes(1)
    expect(run).toHaveBeenCalledWith('Total revenue', expect.anything())
  })

  it("a failed widget does not erase another widget's successful result", async () => {
    const w1 = widget({ id: 1, question: 'Q1' })
    const w2 = widget({ id: 2, question: 'Q2' })
    run.mockImplementation((question) =>
      question === 'Q1'
        ? Promise.resolve(buildAnalysisResponse())
        : Promise.reject(new ApiError(500, 'internal_error', 'boom')),
    )

    await useDashboardStore.getState().runWidgetAnalysis(w1)
    await useDashboardStore.getState().runWidgetAnalysis(w2)

    expect(useDashboardStore.getState().widgetAnalyses[2]?.status).toBe('error')
    expect(useDashboardStore.getState().widgetAnalyses[2]?.error).toMatchObject({
      code: 'internal_error',
    })
    expect(useDashboardStore.getState().widgetAnalyses[1]?.status).toBe('success')
  })
})

describe('reset', () => {
  it('clears all state', () => {
    useDashboardStore.setState({
      dashboards: [summary()],
      currentDashboard: detail({ widgets: [widget()] }),
      widgetAnalyses: { 1: { status: 'success', response: buildAnalysisResponse() } },
    })

    useDashboardStore.getState().reset()

    expect(useDashboardStore.getState().dashboards).toEqual([])
    expect(useDashboardStore.getState().currentDashboard).toBeUndefined()
    expect(useDashboardStore.getState().widgetAnalyses).toEqual({})
  })
})
