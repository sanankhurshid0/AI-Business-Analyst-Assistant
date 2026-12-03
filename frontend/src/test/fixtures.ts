import type { AnalysisResponse, ChartSpec, ExecutionResult, QuerySpec } from '@/types/api'

/** A minimal, valid `AnalysisResponse` for tests - override only what each test checks. */
export function buildAnalysisResponse(overrides: Partial<AnalysisResponse> = {}): AnalysisResponse {
  const result: ExecutionResult = {
    columns: ['revenue'],
    rows: [{ revenue: 10 }],
    row_count: 1,
    truncated: false,
    elapsed_ms: 1,
  }
  const querySpec: QuerySpec = {
    metric: 'revenue',
    dimensions: [],
    filters: [],
    time_range: null,
    question_type: 'lookup',
    assumptions: [],
  }
  return {
    question: 'q',
    query_spec: querySpec,
    analysis: {
      kind: 'kpi',
      kpi: { operation: 'sum', column: 'revenue', value: 10, row_count: 1, excluded_row_count: 0 },
      trend: null,
      outliers: null,
      comparison: null,
      root_cause: null,
    },
    queries: [
      {
        purpose: 'primary',
        question: 'q',
        sql: 'SELECT SUM(revenue) AS revenue FROM sales',
        result,
        attempts: 1,
        retries: [],
      },
    ],
    query_count: 1,
    max_queries: 4,
    chart: {
      chart_type: 'number',
      title: 'sum of revenue',
      metric_label: 'revenue',
      value_format: 'number',
      x_label: null,
      y_label: null,
      value: 10,
      points: [],
    } satisfies ChartSpec,
    limitations: [],
    provider: 'gemini',
    model: 'gemini-2.5-flash',
    total_latency_ms: 5,
    ...overrides,
  }
}
