import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { formatTooltipValue } from '@/charts/tooltip'
import { formatChartValue } from '@/lib/format'
import type { ChartSpec } from '@/types/api'

/** A bar chart: a scalar comparison, a grouped comparison, or ranked root-cause findings. */
export function BarChartView({ chart }: { chart: ChartSpec }) {
  return (
    <div className="h-64 w-full min-w-0" role="img" aria-label={chart.title}>
      <ResponsiveContainer
        width="100%"
        height="100%"
        initialDimension={{ width: 480, height: 256 }}
      >
        <BarChart data={chart.points} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
          <XAxis
            dataKey="label"
            tick={{ fontSize: 12 }}
            stroke="var(--color-muted-foreground)"
            interval={0}
            angle={chart.points.length > 4 ? -20 : 0}
            textAnchor={chart.points.length > 4 ? 'end' : 'middle'}
            height={chart.points.length > 4 ? 48 : 24}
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
          <Bar
            dataKey="value"
            fill="var(--color-primary)"
            name={chart.metric_label}
            radius={[4, 4, 0, 0]}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
