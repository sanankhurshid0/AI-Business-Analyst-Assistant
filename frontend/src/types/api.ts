/** Types mirroring the backend's Pydantic schemas (see backend/schemas). */

export interface ColumnInfo {
  name: string
  type: string
  nullable: boolean
  primary_key: boolean
  description: string | null
}

export interface ForeignKeyInfo {
  columns: string[]
  referred_table: string
  referred_columns: string[]
}

export interface CheckConstraintInfo {
  name: string | null
  expression: string
}

export interface IndexInfo {
  name: string
  columns: string[]
  unique: boolean
}

export interface TableInfo {
  name: string
  description: string | null
  columns: ColumnInfo[]
  primary_key: string[]
  foreign_keys: ForeignKeyInfo[]
  unique_constraints: string[][]
  check_constraints: CheckConstraintInfo[]
  indexes: IndexInfo[]
}

export interface RelationshipInfo {
  from_table: string
  from_columns: string[]
  to_table: string
  to_columns: string[]
}

export interface DatabaseSchema {
  dialect: string
  tables: TableInfo[]
  relationships: RelationshipInfo[]
}

export interface DatabaseConnectionInfo {
  connection_id: string
  name: string
  dialect: string
}

export interface TablePreview {
  table: string
  columns: string[]
  rows: Record<string, unknown>[]
  limit: number
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  service: string
  version: string
  environment: string
  database: 'ok' | 'unavailable'
  llm: 'configured' | 'not_configured'
  llm_provider: string
}

/** One condition extracted from a question, e.g. category = Electronics. */
export interface QueryFilter {
  field: string
  operator: '=' | '!=' | '>' | '<' | '>=' | '<=' | 'in' | 'between' | 'like'
  value: string
}

/** The structured interpretation of a business question (stage 1 of Text-to-SQL). */
export interface QuerySpec {
  metric: string
  dimensions: string[]
  filters: QueryFilter[]
  time_range: string | null
  question_type: 'lookup' | 'comparison' | 'ranking' | 'trend' | 'root_cause' | 'other'
  assumptions: string[]
}

/** The Text-to-SQL pipeline's proposal. The SQL is not executed until Phase 8. */
export interface TextToSqlResponse {
  question: string
  query_spec: QuerySpec
  sql: string
  assumptions: string[]
  explanation: string
  dialect: string
  provider: string
  model: string
  intent_latency_ms: number
  sql_latency_ms: number
  total_latency_ms: number
}

/** The envelope every backend error uses. */
export interface ApiErrorBody {
  error: { code: string; message: string; details?: unknown; request_id?: string | null }
}

// -- Analysis & charts (Phase 9 / Phase 10) ---------------------------------------------

/** The rows a validated, read-only SQL statement actually produced. */
export interface ExecutionResult {
  columns: string[]
  rows: Record<string, unknown>[]
  row_count: number
  truncated: boolean
  elapsed_ms: number
}

/** One rejected SQL-generation attempt, kept for audit. */
export interface RetryAttempt {
  attempt: number
  sql: string
  error_code: string
  error_message: string
}

/** One SQL query actually run in support of an analysis. */
export interface AnalysisQueryRecord {
  purpose: string
  question: string
  sql: string
  result: ExecutionResult
  attempts: number
  retries: RetryAttempt[]
}

export type KpiOperation = 'sum' | 'avg' | 'count' | 'min' | 'max' | 'ratio'

export interface KpiResult {
  operation: KpiOperation
  column: string
  value: number
  row_count: number
  excluded_row_count: number
}

export interface TrendPoint {
  period: string
  value: number
  change_abs: number | null
  change_pct: number | null
  direction: 'up' | 'down' | 'flat' | null
}

export interface LinearTrend {
  slope: number
  intercept: number
  direction: 'up' | 'down' | 'flat'
}

export interface TrendResult {
  period_column: string
  value_column: string
  points: TrendPoint[]
  overall_change_abs: number
  overall_change_pct: number | null
  linear_trend: LinearTrend | null
  row_count: number
  excluded_row_count: number
}

export interface Outlier {
  row_index: number
  value: number
  score: number
}

export interface OutlierResult {
  column: string
  method: 'zscore' | 'iqr'
  threshold: number
  outliers: Outlier[]
  row_count: number
  excluded_row_count: number
}

export type GroupStatus = 'present_in_both' | 'appeared' | 'disappeared'

export interface ComparisonGroup {
  key: string
  status: GroupStatus
  baseline_value: number | null
  comparison_value: number | null
  change_abs: number
  change_pct: number | null
}

export interface ComparisonResult {
  value_column: string
  group_column: string | null
  groups: ComparisonGroup[]
  baseline_total: number
  comparison_total: number
  total_change_abs: number
  total_change_pct: number | null
}

export interface RootCauseFinding {
  dimension: string
  key: string
  change_abs: number
  contribution_pct: number
  supporting_query_index: number
}

export interface SupportingQuery {
  purpose: string
  question: string
  sql: string
  result: ExecutionResult
  attempts: number
}

export interface RootCauseResult {
  metric_column: string
  period_column: string
  baseline_period: string
  target_period: string
  overall_change_abs: number
  overall_change_pct: number | null
  findings: RootCauseFinding[]
  queries: SupportingQuery[]
  resolved: boolean
  limitations: string[]
}

export type AnalysisKind =
  'kpi' | 'multi_kpi' | 'trend' | 'comparison' | 'root_cause' | 'unsupported'

/** The one analysis actually performed for a question; only the field matching `kind` is set. */
export interface AnalysisResult {
  kind: AnalysisKind
  kpi: KpiResult | null
  /** Set only when `kind` is `multi_kpi`: one verified KPI per requested metric. */
  kpis?: KpiResult[] | null
  trend: TrendResult | null
  outliers: OutlierResult | null
  comparison: ComparisonResult | null
  root_cause: RootCauseResult | null
}

export type ChartType = 'number' | 'line' | 'bar'
export type ChartValueFormat = 'number' | 'currency' | 'percent'

/** One (label, value) pair on a line or bar chart. */
export interface ChartPoint {
  label: string
  value: number
}

/**
 * A deterministic chart built purely from an `AnalysisResult`'s own numbers
 * (backend `backend/visualization/builder.py`) - never LLM-generated. For
 * `chart_type: 'number'`, `value` is set and `points` is empty; for `'line'`
 * or `'bar'`, `points` holds at least one entry and `value` is null.
 */
export interface ChartSpec {
  chart_type: ChartType
  title: string
  metric_label: string
  value_format: ChartValueFormat
  x_label: string | null
  y_label: string | null
  value: number | null
  points: ChartPoint[]
}

/** The full `POST /api/v1/analysis/execute` result. */
export interface AnalysisResponse {
  question: string
  query_spec: QuerySpec
  analysis: AnalysisResult
  queries: AnalysisQueryRecord[]
  query_count: number
  max_queries: number
  chart: ChartSpec | null
  limitations: string[]
  provider: string
  model: string
  total_latency_ms: number
}

// -- Dashboards (Phase 11) ---------------------------------------------------------------

/**
 * One widget, as returned in a dashboard's detail view
 * (`backend/schemas/dashboard.py:DashboardWidgetOut`). Carries only the
 * saved `question` and its display metadata - no stored analysis result:
 * opening a dashboard re-runs `question` through `runAnalysis` fresh.
 */
export interface DashboardWidget {
  id: number
  position: number
  title: string
  question: string
  created_at: string
}

/** One dashboard, as listed on the dashboard list page - no widget detail (`DashboardSummary`). */
export interface DashboardSummary {
  id: number
  name: string
  widget_count: number
  created_at: string
  updated_at: string
}

/** One dashboard with its widgets, in display order (`DashboardDetail`). */
export interface DashboardDetail {
  id: number
  name: string
  created_at: string
  updated_at: string
  widgets: DashboardWidget[]
}

/** `POST /api/v1/dashboards` request body (`DashboardCreate`). */
export interface DashboardCreateRequest {
  name: string
}

/** `PATCH /api/v1/dashboards/{id}` request body (`DashboardRename`). */
export interface DashboardRenameRequest {
  name: string
}

/** `POST /api/v1/dashboards/{id}/widgets` request body (`WidgetCreate`). */
export interface WidgetCreateRequest {
  title: string
  question: string
}

/**
 * `PATCH /api/v1/dashboards/{id}/widgets/{widget_id}` request body
 * (`WidgetUpdate`). At least one field must be given - the backend rejects
 * an all-`undefined` body as a validation error (422), same as it rejects
 * an empty/whitespace-only `title` or `question` when one *is* given.
 */
export interface WidgetUpdateRequest {
  title?: string
  question?: string
  position?: number
}
