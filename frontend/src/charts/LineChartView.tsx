import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { formatTooltipValue } from '@/charts/tooltip'
import { formatChartValue } from '@/lib/format'
import type { ChartSpec } from '@/types/api'

/** A period-over-period line chart (trend analysis). */
export function LineChartView({ chart }: { chart: ChartSpec }) {
  return (
    <div className="h-64 w-full min-w-0" role="img" aria-label={chart.title}>
      <ResponsiveContainer
        width="100%"
        height="100%"
        initialDimension={{ width: 480, height: 256 }}
      >
        <LineChart data={chart.points} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
          <XAxis
            dataKey="label"
            tick={{ fontSize: 12 }}
            stroke="var(--color-muted-foreground)"
            label={
              chart.x_label ? { value: chart.x_label, position: 'bottom', fontSize: 11 } : undefined
            }
          />
          <YAxis
            tick={{ fontSize: 12 }}
            stroke="var(--color-muted-foreground)"
            tickFormatter={(value: number) => formatChartValue(value, chart.value_format)}
            width={64}
          />
          <Tooltip
            formatter={formatTooltipValue(chart.value_format)}
            contentStyle={{ fontSize: 12 }}
          />
          <Line
            type="monotone"
            dataKey="value"
            stroke="var(--color-primary)"
            strokeWidth={2}
            dot={{ r: 3 }}
            name={chart.metric_label}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
