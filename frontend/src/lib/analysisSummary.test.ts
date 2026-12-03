import { describe, expect, it } from 'vitest'
import { summarizeAnalysis } from '@/lib/analysisSummary'
import { buildAnalysisResponse } from '@/test/fixtures'
import type { AnalysisResult } from '@/types/api'

describe('summarizeAnalysis', () => {
  it('summarizes a kpi result', () => {
    const summary = summarizeAnalysis(buildAnalysisResponse())

    expect(summary).toContain('SUM')
    expect(summary).toContain('revenue')
    expect(summary).toContain('10')
  })

  it('summarizes a trend result with its overall change', () => {
    const analysis: AnalysisResult = {
      kind: 'trend',
      kpi: null,
      trend: {
        period_column: 'month',
        value_column: 'revenue',
        points: [
          { period: '2026-06', value: 100, change_abs: null, change_pct: null, direction: null },
          { period: '2026-07', value: 80, change_abs: -20, change_pct: -0.2, direction: 'down' },
        ],
        overall_change_abs: -20,
        overall_change_pct: -0.2,
        linear_trend: null,
        row_count: 2,
        excluded_row_count: 0,
      },
      outliers: null,
      comparison: null,
      root_cause: null,
    }

    const summary = summarizeAnalysis(buildAnalysisResponse({ analysis }))

    expect(summary).toContain('revenue')
    expect(summary).toContain('2 periods')
    expect(summary).toContain('-20')
    expect(summary).toContain('-20.0%')
  })

  it('summarizes a comparison result', () => {
    const analysis: AnalysisResult = {
      kind: 'comparison',
      kpi: null,
      trend: null,
      outliers: null,
      comparison: {
        value_column: 'revenue',
        group_column: null,
        groups: [
          {
            key: '(all)',
            status: 'present_in_both',
            baseline_value: 100,
            comparison_value: 80,
            change_abs: -20,
            change_pct: -0.2,
          },
        ],
        baseline_total: 100,
        comparison_total: 80,
        total_change_abs: -20,
        total_change_pct: -0.2,
      },
      root_cause: null,
    }

    const summary = summarizeAnalysis(buildAnalysisResponse({ analysis }))

    expect(summary).toContain('100')
    expect(summary).toContain('80')
    expect(summary).toContain('-20')
  })

  it('summarizes a resolved root-cause result by naming the top driver', () => {
    const analysis: AnalysisResult = {
      kind: 'root_cause',
      kpi: null,
      trend: null,
      outliers: null,
      comparison: null,
      root_cause: {
        metric_column: 'revenue',
        period_column: 'month',
        baseline_period: '2026-06',
        target_period: '2026-07',
        overall_change_abs: -82090.74,
        overall_change_pct: -0.2421,
        findings: [
          {
            dimension: 'category',
            key: 'Electronics',
            change_abs: -62766.4,
            contribution_pct: 0.7646,
            supporting_query_index: 1,
          },
        ],
        queries: [],
        resolved: true,
        limitations: [],
      },
    }

    const summary = summarizeAnalysis(buildAnalysisResponse({ analysis }))

    expect(summary).toContain('Electronics')
    expect(summary).toContain('category')
    expect(summary).toContain('+76.5%')
  })

  it('summarizes an unresolved root-cause result without naming a driver', () => {
    const analysis: AnalysisResult = {
      kind: 'root_cause',
      kpi: null,
      trend: null,
      outliers: null,
      comparison: null,
      root_cause: {
        metric_column: 'revenue',
        period_column: 'month',
        baseline_period: '2026-06',
        target_period: '2026-07',
        overall_change_abs: -20,
        overall_change_pct: null,
        findings: [],
        queries: [],
        resolved: false,
        limitations: ['Insufficient evidence after 1 query.'],
      },
    }

    // AnalysisService.run() propagates a RootCauseResult's own `limitations`
    // into the top-level `AnalysisResponse.limitations` it returns (see
    // backend/analysis/service.py); summarizeAnalysis renders only that
    // top-level list; it does not reach into `analysis.root_cause.limitations`
    // itself, so the fixture mirrors that propagation here.
    const summary = summarizeAnalysis(
      buildAnalysisResponse({ analysis, limitations: analysis.root_cause!.limitations }),
    )

    expect(summary).toContain('No single dimension explained')
    expect(summary).toContain('Insufficient evidence after 1 query.')
  })

  it('summarizes an unsupported result', () => {
    const analysis: AnalysisResult = {
      kind: 'unsupported',
      kpi: null,
      trend: null,
      outliers: null,
      comparison: null,
      root_cause: null,
    }

    const summary = summarizeAnalysis(buildAnalysisResponse({ analysis }))

    expect(summary).toContain('no deterministic analysis')
  })

  it('summarizes a multi_kpi result with one line per KPI', () => {
    const analysis: AnalysisResult = {
      kind: 'multi_kpi',
      kpi: null,
      kpis: [
        {
          operation: 'sum',
          column: 'total_revenue',
          value: 1000,
          row_count: 1,
          excluded_row_count: 0,
        },
        {
          operation: 'sum',
          column: 'total_profit',
          value: 210.5,
          row_count: 1,
          excluded_row_count: 0,
        },
        {
          operation: 'ratio',
          column: 'profit/revenue',
          value: 0.2105,
          row_count: 1,
          excluded_row_count: 0,
        },
      ],
      trend: null,
      outliers: null,
      comparison: null,
      root_cause: null,
    }

    const summary = summarizeAnalysis(buildAnalysisResponse({ analysis }))

    expect(summary).toContain('- **SUM** of `total_revenue`: **$1,000.00**')
    expect(summary).toContain('- **SUM** of `total_profit`: **$210.50**')
    expect(summary).toContain('- **RATIO** of `profit/revenue`: **21.05%**')
  })

  it('says no result was computed for a multi_kpi analysis without kpis', () => {
    const analysis: AnalysisResult = {
      kind: 'multi_kpi',
      kpi: null,
      kpis: null,
      trend: null,
      outliers: null,
      comparison: null,
      root_cause: null,
    }

    const summary = summarizeAnalysis(buildAnalysisResponse({ analysis }))

    expect(summary).toContain('No result was computed.')
  })

  it('appends limitations as a Notes section', () => {
    const summary = summarizeAnalysis(
      buildAnalysisResponse({ limitations: ['Outlier detection was skipped: too few points.'] }),
    )

    expect(summary).toContain('**Notes:**')
    expect(summary).toContain('- Outlier detection was skipped: too few points.')
  })
})
