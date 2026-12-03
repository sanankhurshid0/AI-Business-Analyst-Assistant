import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { NumberChart } from '@/charts/NumberChart'
import type { ChartSpec } from '@/types/api'

function buildChart(overrides: Partial<ChartSpec> = {}): ChartSpec {
  return {
    chart_type: 'number',
    title: 'sum of revenue',
    metric_label: 'revenue',
    value_format: 'number',
    x_label: null,
    y_label: null,
    value: 6065800.28,
    points: [],
    ...overrides,
  }
}

describe('NumberChart', () => {
  it('renders the metric label and a formatted number value', () => {
    render(<NumberChart chart={buildChart()} />)

    expect(screen.getByText('revenue')).toBeInTheDocument()
    expect(screen.getByText('6,065,800.28')).toBeInTheDocument()
  })

  it('is accessible as an image carrying the chart title', () => {
    render(<NumberChart chart={buildChart({ title: 'sum of revenue' })} />)

    expect(screen.getByRole('img', { name: 'sum of revenue' })).toBeInTheDocument()
  })

  it('formats a percent value with a sign and one decimal place', () => {
    render(<NumberChart chart={buildChart({ value_format: 'percent', value: 0.7646 })} />)

    expect(screen.getByText('+76.5%')).toBeInTheDocument()
  })

  it('formats a currency value with a dollar sign', () => {
    render(<NumberChart chart={buildChart({ value_format: 'currency', value: 1500 })} />)

    expect(screen.getByText('$1,500')).toBeInTheDocument()
  })

  it('renders nothing rather than a fabricated value when value is missing', () => {
    // `value` is only ever null for 'line'/'bar' per the backend's ChartSpec
    // invariant, and ChartView only renders this component for 'number' - but
    // NumberChart itself must not crash or invent a number if it ever happens.
    const { container } = render(<NumberChart chart={buildChart({ value: null })} />)

    expect(container).toBeEmptyDOMElement()
  })
})
