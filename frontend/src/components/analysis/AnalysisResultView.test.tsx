import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { AnalysisResultView } from '@/components/analysis/AnalysisResultView'
import { buildAnalysisResponse } from '@/test/fixtures'

describe('AnalysisResultView', () => {
  it('renders the summary headline for a kpi result', () => {
    render(<AnalysisResultView analysis={buildAnalysisResponse()} />)

    expect(screen.getByText(/SUM/)).toBeInTheDocument()
    expect(screen.getAllByText(/revenue/).length).toBeGreaterThan(0)
  })

  it('renders the results table for the primary query', () => {
    render(
      <AnalysisResultView
        analysis={buildAnalysisResponse({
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
        })}
      />,
    )

    expect(screen.getByText('answer')).toBeInTheDocument() // column header
    expect(screen.getByText('42')).toBeInTheDocument() // cell
  })

  it('renders the chart when one is present', () => {
    render(<AnalysisResultView analysis={buildAnalysisResponse()} />)

    expect(screen.getByRole('img', { name: 'sum of revenue' })).toBeInTheDocument()
  })

  it('renders no chart when the response has none', () => {
    render(<AnalysisResultView analysis={buildAnalysisResponse({ chart: null })} />)

    expect(screen.queryByRole('img')).not.toBeInTheDocument()
  })

  it('appends limitations as a Notes section', () => {
    render(
      <AnalysisResultView
        analysis={buildAnalysisResponse({ limitations: ['Only the last 12 months were queried.'] })}
      />,
    )

    expect(screen.getByText('Notes:')).toBeInTheDocument()
    expect(screen.getByText('Only the last 12 months were queried.')).toBeInTheDocument()
  })

  it('shows the unsupported-analysis message and no fabricated chart or table rows', () => {
    render(
      <AnalysisResultView
        analysis={buildAnalysisResponse({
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
        })}
      />,
    )

    expect(screen.getByText(/no deterministic analysis for this question/i)).toBeInTheDocument()
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
    expect(screen.getByText(/the query returned no rows/i)).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('renders no table at all when there is no primary query result', () => {
    render(<AnalysisResultView analysis={buildAnalysisResponse({ queries: [] })} />)

    expect(screen.queryByText(/the query returned no rows/i)).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })
})
