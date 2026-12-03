import { cloneElement, type ReactElement } from 'react'
import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ChartView } from '@/charts/ChartView'
import type { ChartSpec, ChartType } from '@/types/api'

// See LineChartView.test.tsx for why only `ResponsiveContainer` is mocked.
vi.mock('recharts', async (importOriginal) => {
  const actual = await importOriginal<typeof import('recharts')>()
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: ReactElement }) =>
      cloneElement(children, { width: 480, height: 256 } as Record<string, unknown>),
  }
})

function buildChart(overrides: Partial<ChartSpec> = {}): ChartSpec {
  return {
    chart_type: 'number',
    title: 'sum of revenue',
    metric_label: 'revenue',
    value_format: 'number',
    x_label: null,
    y_label: null,
    value: 100,
    points: [],
    ...overrides,
  }
}

describe('ChartView', () => {
  it('renders a number card for chart_type "number"', () => {
    const { container } = render(<ChartView chart={buildChart({ chart_type: 'number' })} />)

    expect(screen.getByText('100')).toBeInTheDocument()
    expect(container.querySelector('svg')).not.toBeInTheDocument()
  })

  it('renders a line chart for chart_type "line"', () => {
    const { container } = render(
      <ChartView
        chart={buildChart({
          chart_type: 'line',
          value: null,
          points: [
            { label: '2026-06', value: 100 },
            { label: '2026-07', value: 80 },
          ],
        })}
      />,
    )

    expect(container.querySelectorAll('.recharts-line-curve')).toHaveLength(1)
  })

  it('renders a bar chart for chart_type "bar"', () => {
    const { container } = render(
      <ChartView
        chart={buildChart({
          chart_type: 'bar',
          value: null,
          points: [{ label: 'Baseline', value: 100 }],
        })}
      />,
    )

    expect(container.querySelectorAll('.recharts-bar-rectangle')).toHaveLength(1)
  })

  it('renders nothing for a chart type it does not recognize, rather than guessing', () => {
    // Defensive: no current backend ChartSpec produces this, but the
    // dispatcher must not crash or silently draw the wrong chart if it did.
    const unknownChart = buildChart({
      chart_type: 'pie' as unknown as ChartType,
      value: null,
      points: [{ label: 'x', value: 1 }],
    })

    const { container } = render(<ChartView chart={unknownChart} />)

    expect(container).toBeEmptyDOMElement()
  })
})
