import { Card, CardContent } from '@/components/ui/card'
import { formatChartValue } from '@/lib/format'
import type { ChartSpec } from '@/types/api'

/** A single KPI value, shown as a card - no charting library needed for one number. */
export function NumberChart({ chart }: { chart: ChartSpec }) {
  // `chart.value` is only ever null for chart_type 'line'/'bar' (see ChartSpec's
  // backend invariant); ChartView only renders this component for 'number'.
  if (chart.value === null) return null
  return (
    <Card className="w-fit min-w-40" role="img" aria-label={chart.title}>
      <CardContent className="pt-4">
        <p className="text-xs text-muted-foreground uppercase">{chart.metric_label}</p>
        <p className="text-2xl font-semibold tabular-nums">
          {formatChartValue(chart.value, chart.value_format)}
        </p>
      </CardContent>
    </Card>
  )
}
