

import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { DashboardsPage } from '@/pages/DashboardsPage'
import * as dashboardService from '@/services/dashboardService'
import { useDashboardStore } from '@/store/dashboardStore'
import type { DashboardSummary } from '@/types/api'

vi.mock('@/services/dashboardService', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/dashboardService')>()),
  listDashboards: vi.fn(),
  createDashboard: vi.fn(),
  renameDashboard: vi.fn(),
  deleteDashboard: vi.fn(),
}))

const listDashboardsApi = vi.mocked(dashboardService.listDashboards)
const createDashboardApi = vi.mocked(dashboardService.createDashboard)
const renameDashboardApi = vi.mocked(dashboardService.renameDashboard)
const deleteDashboardApi = vi.mocked(dashboardService.deleteDashboard)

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

function renderPage() {
  return render(
    <MemoryRouter>
      <DashboardsPage />
    </MemoryRouter>,
  )
}

beforeEach(() => {
  useDashboardStore.getState().reset()
  listDashboardsApi.mockReset()
  createDashboardApi.mockReset()
  renameDashboardApi.mockReset()
  deleteDashboardApi.mockReset()
})

describe('DashboardsPage', () => {
  it('loads and shows each dashboard with its saved insight count', async () => {
    listDashboardsApi.mockResolvedValue([summary()])
    renderPage()

    expect(await screen.findByRole('link', { name: 'Sales overview' })).toHaveAttribute(
      'href',
      '/dashboards/1',
    )
    expect(screen.getByText('2 saved insights')).toBeInTheDocument()
  })

  it('shows an empty state when there are no dashboards', async () => {
    listDashboardsApi.mockResolvedValue([])
    renderPage()

    expect(
      await screen.findByText('Your dashboard space is empty'),
    ).toBeInTheDocument()
  })

  it('shows an API error with a retry action', async () => {
    listDashboardsApi.mockRejectedValue(new Error('boom'))
    renderPage()

    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /try again/i })).toBeInTheDocument()
  })

  it('creates a dashboard and prevents duplicate submissions while it is in flight', async () => {
    listDashboardsApi.mockResolvedValue([])

    let resolveCreate: (value: DashboardSummary) => void = () => {}

    createDashboardApi.mockReturnValue(
      new Promise((resolve) => {
        resolveCreate = resolve
      }),
    )

    const user = userEvent.setup()
    renderPage()

    await screen.findByText('Your dashboard space is empty')

    const input = screen.getByLabelText('Dashboard name')
    await user.type(input, 'New dashboard')

    const createButton = screen.getByRole('button', { name: 'Create dashboard' })
    await user.click(createButton)

    expect(screen.getByRole('button', { name: /creating/i })).toBeDisabled()
    expect(createDashboardApi).toHaveBeenCalledTimes(1)

    // A second click while the request is in flight must not send another request.
    await user.click(screen.getByRole('button', { name: /creating/i }))
    expect(createDashboardApi).toHaveBeenCalledTimes(1)

    resolveCreate(summary({ id: 2, name: 'New dashboard', widget_count: 0 }))

    expect(await screen.findByRole('link', { name: 'New dashboard' })).toBeInTheDocument()
    expect(input).toHaveValue('')
  })

  it('does not submit an empty or whitespace-only name', async () => {
    listDashboardsApi.mockResolvedValue([])

    const user = userEvent.setup()
    renderPage()

    await screen.findByText('Your dashboard space is empty')

    expect(
      screen.getByRole('button', { name: 'Create dashboard' }),
    ).toBeDisabled()

    await user.type(screen.getByLabelText('Dashboard name'), '   ')

    expect(
      screen.getByRole('button', { name: 'Create dashboard' }),
    ).toBeDisabled()

    expect(createDashboardApi).not.toHaveBeenCalled()
  })

  it('renames a dashboard', async () => {
    listDashboardsApi.mockResolvedValue([summary()])
    renameDashboardApi.mockResolvedValue(summary({ name: 'Renamed' }))

    const user = userEvent.setup()
    renderPage()

    await screen.findByRole('link', { name: 'Sales overview' })

    await user.click(screen.getByRole('button', { name: 'Rename Sales overview' }))

    const renameInput = screen.getByLabelText('Rename Sales overview')
    await user.clear(renameInput)
    await user.type(renameInput, 'Renamed')

    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(renameDashboardApi).toHaveBeenCalledWith(1, { name: 'Renamed' })

    expect(
      await screen.findByRole('link', { name: 'Renamed' }),
    ).toBeInTheDocument()
  })

  it('cancels a rename without submitting a request', async () => {
    listDashboardsApi.mockResolvedValue([summary()])

    const user = userEvent.setup()
    renderPage()

    await screen.findByRole('link', { name: 'Sales overview' })

    await user.click(screen.getByRole('button', { name: 'Rename Sales overview' }))
    await user.click(screen.getByRole('button', { name: 'Cancel' }))

    expect(renameDashboardApi).not.toHaveBeenCalled()

    expect(
      screen.getByRole('link', { name: 'Sales overview' }),
    ).toBeInTheDocument()
  })

  it('deletes a dashboard and removes it from the list', async () => {
    listDashboardsApi.mockResolvedValue([
      summary(),
      summary({ id: 2, name: 'Other' }),
    ])

    deleteDashboardApi.mockResolvedValue(undefined)

    const user = userEvent.setup()
    renderPage()

    await screen.findByRole('link', { name: 'Sales overview' })

    await user.click(screen.getByRole('button', { name: 'Delete Sales overview' }))

    expect(deleteDashboardApi).toHaveBeenCalledWith(1)

    await screen.findByRole('link', { name: 'Other' })

    expect(
      screen.queryByRole('link', { name: 'Sales overview' }),
    ).not.toBeInTheDocument()
  })

  it('surfaces a create failure as an API error', async () => {
    listDashboardsApi.mockResolvedValue([])

    createDashboardApi.mockRejectedValue(
      new Error('The maximum of 50 dashboards already exists.'),
    )

    const user = userEvent.setup()
    renderPage()

    await screen.findByText('Your dashboard space is empty')

    await user.type(
      screen.getByLabelText('Dashboard name'),
      'One too many',
    )

    await user.click(
      screen.getByRole('button', { name: 'Create dashboard' }),
    )

    const alert = await screen.findByRole('alert')

    expect(
      within(alert).getByText(/maximum of 50 dashboards/i),
    ).toBeInTheDocument()
  })
})
