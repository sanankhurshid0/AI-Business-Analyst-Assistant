import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { ResultsTable } from '@/components/chat/ResultsTable'
import type { ExecutionResult } from '@/types/api'

describe('ResultsTable', () => {
  it('renders columns and rows', () => {
    const result: ExecutionResult = {
      columns: ['month', 'revenue'],
      rows: [
        { month: '2026-06', revenue: 100 },
        { month: '2026-07', revenue: 80 },
      ],
      row_count: 2,
      truncated: false,
      elapsed_ms: 1,
    }

    render(<ResultsTable result={result} />)

    expect(screen.getByText('month')).toBeInTheDocument()
    expect(screen.getByText('revenue')).toBeInTheDocument()
    expect(screen.getByText('2026-06')).toBeInTheDocument()
    expect(screen.getByText('80')).toBeInTheDocument()
  })

  it('renders null cells as an em dash, not a fabricated value', () => {
    const result: ExecutionResult = {
      columns: ['category'],
      rows: [{ category: null }],
      row_count: 1,
      truncated: false,
      elapsed_ms: 1,
    }

    render(<ResultsTable result={result} />)

    expect(screen.getByText('—')).toBeInTheDocument()
  })

  it('shows a message instead of an empty table when there are no rows', () => {
    const result: ExecutionResult = {
      columns: ['revenue'],
      rows: [],
      row_count: 0,
      truncated: false,
      elapsed_ms: 1,
    }

    render(<ResultsTable result={result} />)

    expect(screen.getByText(/the query returned no rows/i)).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('caps displayed rows and reports how many are hidden', () => {
    const rows = Array.from({ length: 75 }, (_, i) => ({ n: i }))
    const result: ExecutionResult = {
      columns: ['n'],
      rows,
      row_count: 75,
      truncated: false,
      elapsed_ms: 1,
    }

    render(<ResultsTable result={result} />)

    expect(screen.getAllByRole('row')).toHaveLength(51) // header + 50 data rows
    expect(screen.getByText(/showing 50 of 75 rows/i)).toBeInTheDocument()
  })

  it('notes when the backend itself reports truncation', () => {
    const result: ExecutionResult = {
      columns: ['n'],
      rows: [{ n: 1 }],
      row_count: 1,
      truncated: true,
      elapsed_ms: 1,
    }

    render(<ResultsTable result={result} />)

    expect(screen.getByText(/more rows were available/i)).toBeInTheDocument()
  })
})
