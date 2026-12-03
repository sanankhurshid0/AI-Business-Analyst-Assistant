/** Render a table cell value as text. */
export function formatCell(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

/** Render a plain number with thousands separators, without inventing precision it doesn't have. */
export function formatNumber(value: number): string {
  if (!Number.isFinite(value)) return String(value)
  const maximumFractionDigits = Number.isInteger(value) ? 0 : Math.abs(value) < 10 ? 4 : 2
  return new Intl.NumberFormat('en-US', { maximumFractionDigits }).format(value)
}

/** Render a signed change, e.g. "+12.3%" or "-82,090.74". */
export function formatSignedPercent(fraction: number): string {
  const sign = fraction > 0 ? '+' : ''
  return `${sign}${(fraction * 100).toFixed(1)}%`
}

/** A chart's own `value_format` (backend `ChartSpec`): how to render one of its values. */
export type ChartValueFormat = 'number' | 'currency' | 'percent'

/** Render one chart value per its declared ``value_format`` - never adds precision the value lacks. */
export function formatChartValue(value: number, format: ChartValueFormat): string {
  if (format === 'percent') return formatSignedPercent(value)
  if (format === 'currency') {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      maximumFractionDigits: 0,
    }).format(value)
  }
  return formatNumber(value)
}
