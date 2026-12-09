
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { App } from '@/App'

describe('App routing', () => {
  it('renders the chat page at the root and a not-found page elsewhere', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.reject(new TypeError('offline'))),
    )

    const { unmount } = render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    )

    expect(
      screen.getByRole('heading', { name: 'AI Analyst Workspace' }),
    ).toBeInTheDocument()

    expect(
      screen.getByRole('link', { name: 'Schema Explorer' }),
    ).toHaveAttribute('href', '/schema')

    expect(await screen.findByText('Backend offline')).toBeInTheDocument()
    unmount()

    render(
      <MemoryRouter initialEntries={['/missing']}>
        <App />
      </MemoryRouter>,
    )

    expect(
      screen.getByRole('heading', { name: 'Page not found' }),
    ).toBeInTheDocument()
  })

  it('has a Dashboards nav link and registers both dashboard routes', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.reject(new TypeError('offline'))),
    )

    const first = render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    )

    expect(
      screen.getByRole('link', { name: 'Dashboards' }),
    ).toHaveAttribute('href', '/dashboards')

    first.unmount()

    const second = render(
      <MemoryRouter initialEntries={['/dashboards']}>
        <App />
      </MemoryRouter>,
    )

    expect(
      screen.getByRole('heading', { name: 'My Dashboards', level: 1 }),
    ).toBeInTheDocument()

    second.unmount()

    render(
      <MemoryRouter initialEntries={['/dashboards/1']}>
        <App />
      </MemoryRouter>,
    )

    expect(
      screen.getByRole('link', { name: 'Back to dashboards' }),
    ).toBeInTheDocument()
  })
})
