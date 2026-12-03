import { cloneElement, type ReactElement } from 'react'
import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { BarChartView } from '@/charts/BarChartView'
import type { ChartSpec } from '@/types/api'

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
    chart_type: 'bar',
    title: 'revenue: baseline vs. comparison',
    metric_label: 'revenue',
    value_format: 'number',
    x_label: null,
    y_label: 'revenue',
    value: null,
    points: [
      { label: 'Baseline', value: 338975.67 },
      { label: 'Comparison', value: 256884.93 },
    ],
    ...overrides,
  }
}

describe('BarChartView', () => {
  it('draws one bar per point, in the order given', () => {
    const { container } = render(<BarChartView chart={buildChart()} />)

    expect(container.querySelectorAll('.recharts-bar-rectangle')).toHaveLength(2)
  })

  it('labels the x-axis with the real point labels, not invented ones', () => {
    render(<BarChartView chart={buildChart()} />)

    expect(screen.getByText('Baseline')).toBeInTheDocument()
    expect(screen.getByText('Comparison')).toBeInTheDocument()
  })

  it('is accessible as an image carrying the chart title', () => {
    render(<BarChartView chart={buildChart({ title: 'revenue: baseline vs. comparison' })} />)

    expect(
      screen.getByRole('img', { name: 'revenue: baseline vs. comparison' }),
    ).toBeInTheDocument()
  })

  it('renders a ranked root-cause chart with more than two bars', () => {
    const { container } = render(
      <BarChartView
        chart={buildChart({
          value_format: 'percent',
          points: [
            { label: 'category: Electronics', value: 0.7646 },
            { label: 'category: Home & Kitchen', value: 0.0865 },
            { label: 'category: Sports & Outdoors', value: 0.0639 },
          ],
        })}
      />,
    )

    expect(container.querySelectorAll('.recharts-bar-rectangle')).toHaveLength(3)
    expect(screen.getByText('category: Electronics')).toBeInTheDocument()
  })

  it('renders no points without crashing', () => {
    const { container } = render(<BarChartView chart={buildChart({ points: [] })} />)

    expect(container.querySelector('svg')).toBeInTheDocument()
    expect(container.querySelectorAll('.recharts-bar-rectangle')).toHaveLength(0)
  })
})
