import { formatNumber, formatSignedPercent } from '@/lib/format'
import type { AnalysisResponse, AnalysisResult } from '@/types/api'

/**
 * Turn an ``AnalysisResponse`` into a short Markdown summary of what it found.
 *
 * Every word here is built from fields already present in ``analysis`` -
 * nothing is inferred, estimated, or phrased more confidently than the data
 * supports. The chart and results table (rendered separately) carry the
 * rest of the detail; this is the one- or two-sentence headline above them.
 */
export function summarizeAnalysis(response: AnalysisResponse): string {
  const lines = [describeAnalysis(response.analysis)]
  if (response.limitations.length > 0) {
    lines.push('', '**Notes:**', ...response.limitations.map((note) => `- ${note}`))
  }
  return lines.join('\n')
}

function describeChange(abs: number, pct: number | null): string {
  return pct === null ? formatNumber(abs) : `${formatNumber(abs)} (${formatSignedPercent(pct)})`
}

function describeAnalysis(analysis: AnalysisResult): string {
  switch (analysis.kind) {
    case 'kpi': {
      const kpi = analysis.kpi
      if (!kpi) return 'No result was computed.'
      const rows = `${kpi.row_count} row${kpi.row_count === 1 ? '' : 's'}`
      return `**${kpi.operation.toUpperCase()}** of \`${kpi.column}\`: **${formatNumber(kpi.value)}** (from ${rows}).`
    }
    case 'multi_kpi': {
      const kpis = analysis.kpis
      if (!kpis || kpis.length === 0) return 'No result was computed.'

      const lines = kpis.map((kpi) => {
        let formattedValue: string

        if (kpi.operation === 'ratio') {
          formattedValue = `${(kpi.value * 100).toFixed(2)}%`
        } else if (
          kpi.column === 'total_revenue' ||
          kpi.column === 'total_profit'
        ) {
          formattedValue = new Intl.NumberFormat('en-US', {
            style: 'currency',
            currency: 'USD',
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
          }).format(kpi.value)
        } else {
          formattedValue = formatNumber(kpi.value)
        }

        return `- **${kpi.operation.toUpperCase()}** of \`${kpi.column}\`: **${formattedValue}**`
      })

      return [`Computed ${kpis.length} KPIs:`, ...lines].join('\n')
    }
    
    case 'trend': {
      const trend = analysis.trend
      if (!trend) return 'No trend result was computed.'
      const change = describeChange(trend.overall_change_abs, trend.overall_change_pct)
      return (
        `**${trend.value_column}** across ${trend.points.length} periods of ` +
        `\`${trend.period_column}\`. Overall change: ${change}.`
      )
    }
    case 'comparison': {
      const comparison = analysis.comparison
      if (!comparison) return 'No comparison result was computed.'
      const change = describeChange(comparison.total_change_abs, comparison.total_change_pct)
      return (
        `**${comparison.value_column}**: ${formatNumber(comparison.baseline_total)} → ` +
        `${formatNumber(comparison.comparison_total)} (change: ${change}).`
      )
    }
    case 'root_cause': {
      const rootCause = analysis.root_cause
      if (!rootCause) return 'No root-cause result was computed.'
      const change = formatNumber(rootCause.overall_change_abs)
      if (!rootCause.resolved || rootCause.findings.length === 0) {
        return (
          `No single dimension explained enough of the ${change} change in ` +
          `**${rootCause.metric_column}** within the query budget.`
        )
      }
      const top = rootCause.findings[0]!
      return (
        `**${rootCause.metric_column}** changed by ${change} from ${rootCause.baseline_period} ` +
        `to ${rootCause.target_period}. Largest driver: **${top.key}** (${top.dimension}), ` +
        `${formatSignedPercent(top.contribution_pct)} of the change.`
      )
    }
    case 'unsupported':
    default:
      return 'There is no deterministic analysis for this question yet — see the results below.'
  }
}
