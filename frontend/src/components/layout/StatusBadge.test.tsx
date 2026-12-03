import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { StatusBadge } from '@/components/layout/StatusBadge'
import { ApiError } from '@/services/api'
import { getHealth } from '@/services/healthService'
import type { HealthResponse } from '@/types/api'

vi.mock('@/services/healthService', () => ({ getHealth: vi.fn() }))

const health = (overrides: Partial<HealthResponse>): HealthResponse => ({
  status: 'ok',
  service: 'AI Business Analyst Assistant',
  version: '0.1.0',
  environment: 'testing',
  database: 'ok',
  llm: 'configured',
  llm_provider: 'gemini',
  ...overrides,
})

describe('StatusBadge', () => {
  it('shows the backend as online with its version', async () => {
    vi.mocked(getHealth).mockResolvedValue(health({}))
    render(<StatusBadge />)

    expect(screen.getByRole('status')).toHaveTextContent('Checking backend…')
    expect(await screen.findByText('Backend online')).toBeInTheDocument()
    expect(screen.getByText('v0.1.0 · testing')).toBeInTheDocument()
    expect(screen.getByText('AI: gemini · ready')).toBeInTheDocument()
  })

  it('says when the AI provider is not configured yet', async () => {
    vi.mocked(getHealth).mockResolvedValue(
      health({ llm: 'not_configured', llm_provider: 'ollama' }),
    )
    render(<StatusBadge />)

    expect(await screen.findByText('AI: ollama · not configured')).toBeInTheDocument()
  })

  it('warns when the database is unavailable', async () => {
    vi.mocked(getHealth).mockResolvedValue(health({ status: 'degraded', database: 'unavailable' }))
    render(<StatusBadge />)

    expect(await screen.findByText('Database unavailable')).toBeInTheDocument()
  })

  it('shows the backend as offline when it cannot be reached', async () => {
    vi.mocked(getHealth).mockRejectedValue(new ApiError(0, 'network_error', 'down'))
    render(<StatusBadge />)

    expect(await screen.findByText('Backend offline')).toBeInTheDocument()
  })
})
