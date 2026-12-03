# backend/analysis

Deterministic metrics and root-cause analysis (Phase 9). Every analyzer here is pure Python arithmetic over an already-validated, already-executed `ExecutionResult` (`backend.schemas.sql_execution`) — none of them call the LLM or run SQL themselves.

| File | Purpose |
|---|---|
| `validation.py` | Shared preconditions every analyzer calls first: `require_not_truncated`, `require_non_empty`, `require_column`, `require_min_rows`, and the numeric-extraction helpers `extract_numeric_value`/`extract_numeric_column` (accept `int`, `float`, and `decimal.Decimal` — see the root `README.md`'s "Important implementation details"). |
| `kpi.py` | `KpiCalculator` — `sum`/`avg`/`count`/`min`/`max` over one column, or a ratio of two columns. |
| `trend.py` | `TrendAnalyzer` — period-over-period change and an optional linear trend over a time series. |
| `outliers.py` | `OutlierDetector` — z-score or IQR outlier detection over one numeric column. |
| `comparison.py` | `ComparisonAnalyzer` — baseline vs. comparison change, scalar or grouped. |
| `contribution.py` | `ContributionAnalyzer` — decomposes a `ComparisonAnalyzer` result into each group's share of the total change. |
| `root_cause.py` | `RootCauseAnalyzer` — orchestrates `TrendAnalyzer` and `ContributionAnalyzer` across multiple queries (issued through an injected `query_runner`, in real use `SqlExecutionPipeline.run`) to explain a decline/rise by dimension. |
| `errors.py` | `AnalysisError` and its subclasses (`AnalysisInsufficientDataError`, `AnalysisTruncatedResultError`, `AnalysisIncompatibleError`) — all `AppError`s, so the API returns the standard JSON error envelope. |
| `service.py` | `AnalysisService.run()` (Checkpoint 9D) — the only orchestration logic this package adds: runs the primary query through `SqlExecutionPipeline`, then the one analyzer `QuerySpec.question_type` implies, then `backend.visualization.builder.build_chart()`. Backs `POST /api/v1/analysis/execute`. A `lookup` question whose `QuerySpec.metrics` lists more than one metric takes a separate multi-KPI path (`kind="multi_kpi"`, one `KpiResult` per metric in `kpis`): it needs exactly one result row, and each KPI's operation is read from the validated SQL's AST — a plain `SUM`/`AVG`/`COUNT`/`MIN`/`MAX` of one column, or a verifiable ratio using `SUM(a) / SUM(b)`, `SUM(a) * 1.0 / SUM(b)`, or `(SUM(a) / SUM(b)) * 100`. Ratios are reported as `ratio` over `a/b`; percentage-scaled results are normalized to decimal values before being returned. Anything it cannot verify (other expressions, two metrics resolving to one column, more than one row) raises `AnalysisIncompatibleError` rather than being labelled by guesswork. No chart is drawn for it (the KPIs can have different units); the response says so in `limitations`. |

A `NULL` value in a numeric column is always treated as an expected, excluded gap (reported as `excluded_row_count`, never silently coerced to zero); a present value that isn't a finite, accepted numeric type is treated as a data problem and raises immediately. See the root `README.md` for how `decimal.Decimal` (PostgreSQL) is handled alongside `int`/`float` (SQLite).

**Status:** Implemented in Phase 9 (Checkpoints 9A-9D, including the Post-9D correctness-fix checkpoint). `decimal.Decimal` support added and verified against a live PostgreSQL database in Phase 11H.

## Multi-KPI Analysis — Percentage and Ratio Handling

### Supported behavior

A lookup question containing multiple metrics can use the multi-KPI execution path.

For example:

`What is our total revenue, total profit, and profit margin?`

The analysis service:

1. Executes the validated primary SQL query.
2. Identifies each requested KPI from the SQL projections.
3. Verifies the aggregation operation for each metric.
4. Creates a separate `KpiResult` for every KPI.
5. Rejects expressions that cannot be safely verified.

### Ratio verification

Ratio metrics are supported when the validated SQL uses a verifiable ratio of two `SUM` expressions.

Supported examples:

```sql
SUM(profit) / SUM(revenue)
```

```sql
SUM(profit) * 1.0 / SUM(revenue)
```

```sql
(SUM(profit) / SUM(revenue)) * 100
```

Parenthesized SQL expressions are unwrapped before verification.

The numerator and denominator must each be a `SUM` of a direct column reference. Unsupported or ambiguous expressions raise `AnalysisIncompatibleError` instead of being incorrectly labelled.

### Percentage normalization

When SQL multiplies a ratio by 100, the backend normalizes the result by dividing by 100 before returning it to the frontend.

This ensures that the frontend receives a decimal ratio.

Example:

- SQL result: `21.03594482342567`
- Backend normalized value: `0.2103594482342567`
- Frontend display: `21.04%`

This avoids displaying an incorrect value such as `2103.59%`.

### Frontend formatting

The frontend formats:

- `total_revenue` and `total_profit` as USD currency with two decimal places.
- Ratio KPIs as percentages with two decimal places.
- Other numeric KPIs using the standard number formatter.

KPIs with different units are displayed separately and are not combined into one chart.

### Verification

- Backend analysis service tests: 32 passed.
- Full backend test suite: 629 passed.
- Frontend test suite: 170 passed.
- TypeScript check: passed.
- Production build: successful.
- Ruff: passed.
- MyPy: passed.
- Live multi-KPI browser test: successful.