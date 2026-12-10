import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { App } from '@/App'
import { describe, expect, it, vi } from 'vitest'
import type { DatabaseSchema, TableInfo } from '@/types/api'

const table = (overrides: Partial<TableInfo> & Pick<TableInfo, 'name'>): TableInfo => ({
  description: null,
  columns: [],
  primary_key: [],
  foreign_keys: [],
  unique_constraints: [],
  check_constraints: [],
  indexes: [],
  ...overrides,
})

const SCHEMA: DatabaseSchema = {
  dialect: 'sqlite',
  tables: [
    table({
      name: 'customers',
      description: 'A customer.',
      columns: [
        {
          name: 'customer_id',
          type: 'INTEGER',
          nullable: false,
          primary_key: true,
          description: null,
        },
        {
          name: 'segment',
          type: 'VARCHAR(20)',
          nullable: false,
          primary_key: false,
          description: 'Consumer, Corporate or Small Business',
        },
      ],
      primary_key: ['customer_id'],
      check_constraints: [{ name: 'ck', expression: "segment IN ('Consumer', 'Corporate')" }],
    }),
    table({
      name: 'orders',
      columns: [
        {
          name: 'order_id',
          type: 'INTEGER',
          nullable: false,
          primary_key: true,
          description: null,
        },
        {
          name: 'customer_id',
          type: 'INTEGER',
          nullable: false,
          primary_key: false,
          description: null,
        },
      ],
      primary_key: ['order_id'],
      foreign_keys: [
        {
          columns: ['customer_id'],
          referred_table: 'customers',
          referred_columns: ['customer_id'],
        },
      ],
    }),
  ],
  relationships: [
    {
      from_table: 'orders',
      from_columns: ['customer_id'],
      to_table: 'customers',
      to_columns: ['customer_id'],
    },
  ],
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}


function stubBackend(schemaResponse: Response): void {
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL) => {
      const url = String(input)

      if (url.includes('/api/v1/databases')) {
        return Promise.resolve(jsonResponse([]))
      }

      if (url.includes('/sample')) {
        const name = url.split('/tables/')[1]?.split('/')[0] ?? ''

        return Promise.resolve(
          jsonResponse({
            table: name,
            columns: ['customer_id'],
            rows: [{ customer_id: 7 }],
            limit: 5,
          }),
        )
      }

      if (url.includes('/health')) {
        return Promise.resolve(
          jsonResponse({
            status: 'ok',
            service: 's',
            version: '0.1.0',
            environment: 'test',
            database: 'ok',
            llm: 'not_configured',
            llm_provider: 'gemini',
          }),
        )
      }

      return Promise.resolve(schemaResponse)
    }),
  )
}


function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
}

describe('SchemaExplorerPage', () => {
  it('lists the tables and shows the first one with keys and rules', async () => {
    stubBackend(jsonResponse(SCHEMA))
    renderAt('/schema')

    const nav = await screen.findByRole('navigation', { name: 'Tables' })
    expect(
      within(nav)
        .getAllByRole('link')
        .map((link) => link.textContent),
    ).toEqual(['customers2', 'orders2'])

    const columns = await screen.findByRole('table', { name: 'Columns of customers' })
    expect(within(columns).getByText('PK')).toBeInTheDocument()
    expect(within(columns).getByText('Consumer, Corporate or Small Business')).toBeInTheDocument()
    expect(screen.getByText("segment IN ('Consumer', 'Corporate')")).toBeInTheDocument()
    expect(
      await screen.findByRole('table', { name: 'Sample rows from customers' }),
    ).toHaveTextContent('7')
  })

  it('opens a table from the URL and links related tables together', async () => {
    stubBackend(jsonResponse(SCHEMA))
    const user = userEvent.setup()
    renderAt('/schema/orders')

    const columns = await screen.findByRole('table', { name: 'Columns of orders' })
    expect(within(columns).getByText('FK')).toBeInTheDocument()

    await user.click(screen.getByRole('link', { name: 'customers.customer_id' }))

    expect(await screen.findByRole('table', { name: 'Columns of customers' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'orders.customer_id' })).toBeInTheDocument()
  })

  it('says so when the requested table does not exist', async () => {
    stubBackend(jsonResponse(SCHEMA))
    renderAt('/schema/nope')

    expect(await screen.findByText(/there is no table called/i)).toBeInTheDocument()
  })

  it("shows the backend's own message when the schema cannot be loaded", async () => {
    stubBackend(
      jsonResponse(
        {
          error: {
            code: 'service_unavailable',
            message: 'The database has no tables.',
            request_id: 'r-1',
          },
        },
        503,
      ),
    )
    renderAt('/schema')

    expect(await screen.findByRole('alert')).toHaveTextContent('The database has no tables.')
    expect(screen.getByText('Request ID: r-1')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})
