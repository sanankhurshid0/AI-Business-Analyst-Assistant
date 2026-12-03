import { BarChartView } from '@/charts/BarChartView'
import { LineChartView } from '@/charts/LineChartView'
import { NumberChart } from '@/charts/NumberChart'
import type { ChartSpec } from '@/types/api'

/**
 * Renders whichever chart a ``ChartSpec`` describes (Phase 10).
 *
 * The dispatch is exhaustive over ``ChartType`` - a chart type this
 * component doesn't recognize renders nothing rather than guessing, the
 * same "never fabricate" rule the backend follows when it has no chart to
 * offer at all.
 */
export function ChartView({ chart }: { chart: ChartSpec }) {
  switch (chart.chart_type) {
    case 'number':
      return <NumberChart chart={chart} />
    case 'line':
      return <LineChartView chart={chart} />
    case 'bar':
      return <BarChartView chart={chart} />
    default:
      return null
  }
}
