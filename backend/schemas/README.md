# backend/schemas

Pydantic schemas for API requests and responses, and for structured LLM output.

| File | Purpose |
|---|---|
| `errors.py`, `health.py` | Error envelope; `/health` response. |
| `schema_info.py` | Discovered database schema (Phase 4). |
| `llm.py` | LLM status and connectivity-check responses (Phase 6). |
| `sql_generation.py` | `SqlGeneration` — the model's structured SQL proposal (Phase 6). |
| `query_spec.py` | `QuerySpec` / `QueryFilter` — the structured business intent (Phase 7). |
| `text_to_sql.py` | `TextToSqlRequest`/`TextToSqlResponse` for `POST /api/v1/sql/generate` (Phase 7); `SqlExecuteResponse` for `POST /api/v1/sql/execute` (Phase 8, Checkpoint 8F) — the validated SQL, its retry history, and the `ExecutionResult` it produced. |
| `sql_validation.py` | `RetryAttempt` / `ValidatedSql` — the retry history and validated SQL produced by `SqlValidationPipeline` (Phase 8, Checkpoint 8D). |
| `sql_execution.py` | `ExecutionResult` — the rows, columns, row count, truncation flag and timing produced by actually running a validated statement (Phase 8, Checkpoint 8E). Carries only what the database returned; never model-generated text. |
| `analysis.py` | `KpiOperation`/`KpiResult` — the Phase 9A KPI shape. The other analyzers' result schemas (`TrendResult`, `OutlierResult`, `ComparisonResult`, `ContributionResult`, `RootCauseResult`) live next to their analyzer in `backend/analysis/`, not here. |
| `analysis_response.py` | `AnalysisResult`/`AnalysisResponse` — the `POST /api/v1/analysis/execute` response shape (Phase 9, Checkpoint 9D): which analysis `kind` ran, its result, the chart, every query issued, and `limitations`. |
| `chart.py` | `ChartSpec`/`ChartPoint` (Phase 10) — the deterministic chart shape `backend.visualization.builder.build_chart()` produces. |
| `dashboard.py` | `DashboardCreate`/`DashboardRename`/`DashboardSummary`/`DashboardDetail`/`WidgetCreate`/`WidgetUpdate`/`DashboardWidgetOut` (Phase 11) — saved-dashboard request/response shapes; field length limits enforced here (see `docs/dashboards.md`). |

**Status:** Implemented across Phases 2, 4, 6, 7, 8 (Checkpoints 8D, 8E, 8F), 9
(Checkpoints 9A-9D), 10, and 11.
