import { formatChartValue, type ChartValueFormat } from '@/lib/format'

/**
 * A Recharts ``Tooltip`` formatter for one of our chart value formats.
 *
 * Recharts' own value type is ``number | string | readonly (number|string)[]
 * | undefined`` (it also tooltips string/category axes); every chart built
 * here only ever puts plain numbers in ``value``, so anything else renders
 * as-is rather than being coerced into a number that was never computed.
 */
export function formatTooltipValue(
  format: ChartValueFormat,
): (value: number | string | readonly (number | string)[] | undefined) => string {
  return (value) => (typeof value === 'number' ? formatChartValue(value, format) : String(value))
}
