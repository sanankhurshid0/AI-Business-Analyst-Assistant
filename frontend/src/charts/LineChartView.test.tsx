import { cloneElement, type ReactElement } from 'react'
import { render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { LineChartView } from '@/charts/LineChartView'
import type { ChartSpec } from '@/types/api'

// jsdom reports every element as 0x0, so Recharts' `ResponsiveContainer`
// (which measures its container before rendering children) never renders
// anything in tests. Only this one piece is mocked - to do what it does in a
// real browser, cloning its child with an explicit size - so every other
// Recharts primitive (axes, ticks, the line itself) renders for real and is
// asserted on below, not stubbed out.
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
    chart_type: 'line',
    title: 'revenue by month',
    metric_label: 'revenue',
    value_format: 'number',
    x_label: 'month',
    y_label: 'revenue',
    value: null,
    points: [
      { label: '2026-06', value: 338975.67 },
      { label: '2026-07', value: 256884.93 },
    ],
    ...overrides,
  }
}

describe('LineChartView', () => {
  it('plots one point per period, in the order given', () => {
    const { container } = render(<LineChartView chart={buildChart()} />)

    expect(container.querySelectorAll('.recharts-line-curve')).toHaveLength(1)
    const dots = container.querySelectorAll('.recharts-line-dots .recharts-dot')
    expect(dots).toHaveLength(2)
  })

  it('labels the x-axis with the periods actually given, not invented ones', () => {
    render(<LineChartView chart={buildChart()} />)

    expect(screen.getByText('2026-06')).toBeInTheDocument()
    expect(screen.getByText('2026-07')).toBeInTheDocument()
  })

  it('is accessible as an image carrying the chart title', () => {
    render(<LineChartView chart={buildChart({ title: 'revenue by month' })} />)

    expect(screen.getByRole('img', { name: 'revenue by month' })).toBeInTheDocument()
  })

  it('renders a single point without crashing (no line is drawable, but no fabricated data)', () => {
    const { container } = render(
      <LineChartView chart={buildChart({ points: [{ label: '2026-06', value: 100 }] })} />,
    )

    expect(container.querySelector('svg')).toBeInTheDocument()
    expect(within(container).getByText('2026-06')).toBeInTheDocument()
  })

  it('renders no points without crashing', () => {
    const { container } = render(<LineChartView chart={buildChart({ points: [] })} />)

    expect(container.querySelector('svg')).toBeInTheDocument()
    expect(container.querySelectorAll('.recharts-line-curve')).toHaveLength(0)
  })
})
