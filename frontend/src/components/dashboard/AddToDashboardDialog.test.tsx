import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AddToDashboardDialog } from '@/components/dashboard/AddToDashboardDialog'
import * as dashboardService from '@/services/dashboardService'
import { useDashboardStore } from '@/store/dashboardStore'
import type { DashboardSummary } from '@/types/api'

vi.mock('@/services/dashboardService', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/dashboardService')>()),
  listDashboards: vi.fn(),
  createDashboard: vi.fn(),
  addWidget: vi.fn(),
}))

const listDashboardsApi = vi.mocked(dashboardService.listDashboards)
const createDashboardApi = vi.mocked(dashboardService.createDashboard)
const addWidgetApi = vi.mocked(dashboardService.addWidget)

function summary(overrides: Partial<DashboardSummary> = {}): DashboardSummary {
  return {
    id: 1,
    name: 'Sales overview',
    widget_count: 2,
    created_at: '2026-10-01T00:00:00Z',
    updated_at: '2026-10-01T00:00:00Z',
    ...overrides,
  }
}

function renderDialog(props: Partial<{ question: string; defaultTitle: string }> = {}) {
  const onClose = vi.fn()
  render(
    <MemoryRouter>
      <AddToDashboardDialog
        onClose={onClose}
        question={props.question ?? 'Total revenue'}
        defaultTitle={props.defaultTitle ?? 'Total revenue'}
      />
    </MemoryRouter>,
  )
  return { onClose }
}

beforeEach(() => {
  useDashboardStore.getState().reset()
  listDashboardsApi.mockReset()
  createDashboardApi.mockReset()
  addWidgetApi.mockReset()
})

describe('AddToDashboardDialog', () => {
  it('loads dashboards, lets the user pick one, and saves the widget with the saved question', async () => {
    listDashboardsApi.mockResolvedValue([summary(), summary({ id: 2, name: 'Ops' })])
    addWidgetApi.mockResolvedValue({
      id: 9,
      position: 2,
      title: 'Total revenue',
      question: 'Total revenue',
      created_at: '2026-10-19T00:00:00Z',
    })
    const user = userEvent.setup()
    renderDialog()

    await screen.findByRole('radio', { name: 'Sales overview' })
    await user.click(screen.getByRole('radio', { name: 'Ops' }))
    await user.click(screen.getByRole('button', { name: 'Save to dashboard' }))

    expect(addWidgetApi).toHaveBeenCalledWith(2, {
      title: 'Total revenue',
      question: 'Total revenue',
    })
    expect(await screen.findByText(/added to .*ops/i)).toBeInTheDocument()
  })

  it('shows a loading state while dashboards are being fetched', () => {
    listDashboardsApi.mockReturnValue(new Promise(() => {})) // never resolves
    renderDialog()

    expect(screen.getByText(/loading dashboards/i)).toBeInTheDocument()
  })

  it('shows an error with retry when the dashboard list fails to load', async () => {
    listDashboardsApi.mockRejectedValue(new Error('offline'))
    const user = userEvent.setup()
    renderDialog()

    const alert = await screen.findByRole('alert')
    expect(alert).toBeInTheDocument()

    listDashboardsApi.mockResolvedValue([summary()])
    await user.click(within(alert).getByRole('button', { name: /try again/i }))

    expect(await screen.findByRole('radio', { name: 'Sales overview' })).toBeInTheDocument()
  })

  it('offers to create a dashboard directly when there are none yet', async () => {
    listDashboardsApi.mockResolvedValue([])
    createDashboardApi.mockResolvedValue(
      summary({ id: 3, name: 'First dashboard', widget_count: 0 }),
    )
    addWidgetApi.mockResolvedValue({
      id: 10,
      position: 0,
      title: 'Total revenue',
      question: 'Total revenue',
      created_at: '2026-10-19T00:00:00Z',
    })
    const user = userEvent.setup()
    renderDialog()

    await screen.findByText(/don.t have any dashboards yet/i)
    expect(screen.queryByRole('radio')).not.toBeInTheDocument()

    await user.type(screen.getByLabelText('New dashboard name'), 'First dashboard')
    await user.click(screen.getByRole('button', { name: 'Save to dashboard' }))

    expect(createDashboardApi).toHaveBeenCalledWith({ name: 'First dashboard' })
    expect(addWidgetApi).toHaveBeenCalledWith(3, {
      title: 'Total revenue',
      question: 'Total revenue',
    })
    expect(await screen.findByText(/added to .*first dashboard/i)).toBeInTheDocument()
  })

  it('lets the user switch to creating a new dashboard even when some already exist', async () => {
    listDashboardsApi.mockResolvedValue([summary()])
    createDashboardApi.mockResolvedValue(
      summary({ id: 4, name: 'Second dashboard', widget_count: 0 }),
    )
    addWidgetApi.mockResolvedValue({
      id: 11,
      position: 0,
      title: 'Total revenue',
      question: 'Total revenue',
      created_at: '2026-10-19T00:00:00Z',
    })
    const user = userEvent.setup()
    renderDialog()

    await screen.findByRole('radio', { name: 'Sales overview' })
    await user.click(screen.getByRole('button', { name: 'Create new dashboard' }))
    await user.type(screen.getByLabelText('New dashboard name'), 'Second dashboard')
    await user.click(screen.getByRole('button', { name: 'Save to dashboard' }))

    expect(createDashboardApi).toHaveBeenCalledWith({ name: 'Second dashboard' })
    expect(await screen.findByText(/added to .*second dashboard/i)).toBeInTheDocument()
  })

  it('shows an actionable error on submission failure and allows retrying', async () => {
    listDashboardsApi.mockResolvedValue([summary()])
    addWidgetApi.mockRejectedValueOnce(
      new Error('The dashboard already has the maximum of 20 widgets.'),
    )
    addWidgetApi.mockResolvedValueOnce({
      id: 12,
      position: 0,
      title: 'Total revenue',
      question: 'Total revenue',
      created_at: '2026-10-19T00:00:00Z',
    })
    const user = userEvent.setup()
    renderDialog()

    await user.click(await screen.findByRole('radio', { name: 'Sales overview' }))
    await user.click(screen.getByRole('button', { name: 'Save to dashboard' }))

    expect(await screen.findByText(/maximum of 20 widgets/i)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Save to dashboard' }))
    expect(await screen.findByText(/added to/i)).toBeInTheDocument()
    expect(addWidgetApi).toHaveBeenCalledTimes(2)
  })

  it('prevents a duplicate submission while one is in flight', async () => {
    listDashboardsApi.mockResolvedValue([summary()])
    let resolveAdd: (
      value: Awaited<ReturnType<typeof dashboardService.addWidget>>,
    ) => void = () => {}
    addWidgetApi.mockReturnValue(new Promise((resolve) => (resolveAdd = resolve)))
    const user = userEvent.setup()
    renderDialog()

    await user.click(await screen.findByRole('radio', { name: 'Sales overview' }))
    const saveButton = screen.getByRole('button', { name: 'Save to dashboard' })
    await user.click(saveButton)

    expect(screen.getByRole('button', { name: 'Saving…' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Saving…' }))
    expect(addWidgetApi).toHaveBeenCalledTimes(1)

    resolveAdd({
      id: 13,
      position: 0,
      title: 'Total revenue',
      question: 'Total revenue',
      created_at: '2026-10-19T00:00:00Z',
    })
    expect(await screen.findByText(/added to/i)).toBeInTheDocument()
  })

  it('disables Save until a title and a dashboard (or new name) are present', async () => {
    listDashboardsApi.mockResolvedValue([summary()])
    renderDialog()
    await screen.findByRole('radio', { name: 'Sales overview' })

    expect(screen.getByRole('button', { name: 'Save to dashboard' })).toBeDisabled()
  })

  it('calls onClose when Cancel is clicked', async () => {
    listDashboardsApi.mockResolvedValue([summary()])
    const user = userEvent.setup()
    const { onClose } = renderDialog()
    await screen.findByRole('radio', { name: 'Sales overview' })

    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('calls onClose on Escape', async () => {
    listDashboardsApi.mockResolvedValue([summary()])
    const user = userEvent.setup()
    const { onClose } = renderDialog()
    await screen.findByRole('radio', { name: 'Sales overview' })

    await user.keyboard('{Escape}')
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('shows a working link to the saved dashboard on success', async () => {
    listDashboardsApi.mockResolvedValue([summary()])
    addWidgetApi.mockResolvedValue({
      id: 14,
      position: 0,
      title: 'Total revenue',
      question: 'Total revenue',
      created_at: '2026-10-19T00:00:00Z',
    })
    const user = userEvent.setup()
    renderDialog()

    await user.click(await screen.findByRole('radio', { name: 'Sales overview' }))
    await user.click(screen.getByRole('button', { name: 'Save to dashboard' }))

    expect(await screen.findByRole('link', { name: 'View dashboard' })).toHaveAttribute(
      'href',
      '/dashboards/1',
    )
  })
})
