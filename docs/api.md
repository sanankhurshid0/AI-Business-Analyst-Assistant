# API reference

Interactive documentation is served by the running application at `/docs`
(Swagger UI) and `/openapi.json`. Every response carries an `X-Request-ID` header.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness, plus whether the database answers. Always 200. |
| GET | `/api/v1/schema` | Full discovered schema: tables, columns, keys, constraints, indexes, relationships. |
| GET | `/api/v1/schema/tables/{table}` | One table. |
| GET | `/api/v1/schema/tables/{table}/sample?limit=10` | First rows of a table, ordered by primary key (`limit` 1 to 100). |
| GET | `/api/v1/llm/status` | Configured provider and model, and whether it is ready. Makes no model call. |
| POST | `/api/v1/llm/check` | One tiny real call to the model. Uses a little quota each time. |
| POST | `/api/v1/sql/generate` | Propose SQL for a business question. Two model calls; never executes the SQL. |
| POST | `/api/v1/sql/execute` | Answer a business question: validate the generated SQL (with retry), run it read-only, return the rows. |
| POST | `/api/v1/analysis/execute` | Answer a business question **and** run the one deterministic analysis (KPI, trend, comparison, or root-cause) its question type implies, plus a chart where one applies. This is what the chat UI calls. |
| POST | `/api/v1/dashboards` | Create a new, empty dashboard. |
| GET | `/api/v1/dashboards` | List every dashboard (name, widget count, timestamps). |
| GET | `/api/v1/dashboards/{id}` | One dashboard's widgets, in display order. |
| PATCH | `/api/v1/dashboards/{id}` | Rename a dashboard. |
| DELETE | `/api/v1/dashboards/{id}` | Delete a dashboard and its widgets. |
| POST | `/api/v1/dashboards/{id}/widgets` | Add a saved question as a widget, appended last. |
| PATCH | `/api/v1/dashboards/{id}/widgets/{widget_id}` | Change a widget's title, question, and/or position. |
| DELETE | `/api/v1/dashboards/{id}/widgets/{widget_id}` | Remove a widget. |

An evaluation endpoint/harness is planned (Phase 13) and not yet implemented.

## Health

```json
{"status":"ok","service":"AI Business Analyst Assistant","version":"0.1.0",
 "environment":"development","database":"ok","llm":"configured","llm_provider":"gemini"}
```

When the database cannot be reached, `status` is `degraded` and `database` is `unavailable`.
`llm` says whether a provider is configured (`configured` or `not_configured`); it makes no
model call, so polling `/health` costs no quota.

## LLM

`GET /api/v1/llm/status`:

```json
{"provider": "gemini", "model": "gemini-2.5-flash", "configured": true, "detail": null}
```

When not configured, `configured` is `false` and `detail` says what to set. The key is never
returned.

`POST /api/v1/llm/check`:

```json
{"provider": "gemini", "model": "gemini-2.5-flash", "reply": "OK", "latency_ms": 412.3,
 "cached": false, "input_tokens": 24, "output_tokens": 1}
```

## Schema

`GET /api/v1/schema` returns:

```json
{
  "dialect": "sqlite",
  "tables": [
    {
      "name": "sales",
      "description": "An order line item (the fact table). Revenue, cost and profit are stored per line.",
      "columns": [
        {"name": "revenue", "type": "NUMERIC(12, 2)", "nullable": false, "primary_key": false,
         "description": "Net revenue = quantity * unit_price * (1 - discount)"}
      ],
      "primary_key": ["sale_id"],
      "foreign_keys": [{"columns": ["order_id"], "referred_table": "orders", "referred_columns": ["order_id"]}],
      "unique_constraints": [],
      "check_constraints": [],
      "indexes": [{"name": "ix_sales_order_id", "columns": ["order_id"], "unique": false}]
    }
  ],
  "relationships": [
    {"from_table": "sales", "from_columns": ["order_id"], "to_table": "orders", "to_columns": ["order_id"]}
  ]
}
```

- Structure comes from the live database. Descriptions come from the ORM models.
- `check_constraints` often list a column's allowed values, for example
  `segment IN ('Consumer', 'Corporate', 'Small Business')`.
- The schema is cached after the first successful discovery. Add `?refresh=true` to re-inspect.
- Bookkeeping tables such as `alembic_version` are excluded.

## SQL

`POST /api/v1/sql/generate` only proposes SQL (`{"question": "..."}` →
`{"sql": "...", "query_spec": {...}, ...}`); it is never executed.

`POST /api/v1/sql/execute` (Phase 8) runs the full pipeline and actually answers the
question:

```json
{
  "question": "Total revenue",
  "query_spec": {"metric": "revenue", "dimensions": [], "filters": [], "time_range": null,
                 "question_type": "lookup", "assumptions": []},
  "sql": "SELECT SUM(revenue) AS total FROM sales",
  "assumptions": [],
  "explanation": "Total revenue across all sales.",
  "attempts": 1,
  "retries": [],
  "dialect": "sqlite",
  "provider": "gemini",
  "model": "gemini-2.5-flash",
  "result": {"columns": ["total"], "rows": [{"total": 1234567.89}], "row_count": 1,
             "truncated": false, "elapsed_ms": 1.2},
  "intent_latency_ms": 310.4,
  "validation_latency_ms": 420.1,
  "execution_latency_ms": 1.8,
  "total_latency_ms": 732.3
}
```

- `sql` has passed the full Checkpoint 8A-8C validation chain (statement allow-list,
  schema validation, `EXPLAIN`) before `result` is produced; nothing is ever executed
  that did not first validate.
- `attempts` / `retries` (Checkpoint 8D): 1 initial attempt + up to `SQL_MAX_RETRIES`
  (default 3) further attempts. `retries` lists any rejected attempts that preceded the
  one actually run — the rejected SQL and the validation error, never model reasoning.
- `result` (Checkpoint 8E) is capped at `SQL_ROW_LIMIT` rows (`truncated: true` when
  more were available) and bounded by `SQL_TIMEOUT_SECONDS` wall-clock time, run through
  a dedicated read-only database connection independent of the one used elsewhere.
- If every attempt is rejected, the response is the standard error envelope with
  `error.code == "sql_validation_exhausted"` and `error.details.attempts` holding the
  full retry history (see Errors below).

## Analysis

`POST /api/v1/analysis/execute` runs the same pipeline as `/api/v1/sql/execute`
(stages 1-5) and then, depending on the question's inferred type, one deterministic
analyzer over the resulting rows, plus a chart where one applies — see
`docs/visualization.md` for the full `kind` -> chart dispatch table.

```json
// request
{"question": "Revenue by month in 2026"}
```

```json
// response (200), abbreviated
{
  "question": "Revenue by month in 2026",
  "query_spec": {"metric": "revenue", "dimensions": ["month"], "question_type": "trend", "...": "..."},
  "analysis": {"kind": "trend", "trend": {"points": [{"period": "2026-01", "value": 48210.5}], "...": "..."}},
  "chart": {"chart_type": "line", "points": [{"label": "2026-01", "value": 48210.5}]},
  "queries": [{"purpose": "primary", "sql": "SELECT ...", "result": {"...": "..."}, "attempts": 1, "retries": []}],
  "query_count": 1,
  "max_queries": 4,
  "limitations": [],
  "provider": "gemini",
  "model": "gemini-2.5-flash",
  "total_latency_ms": 732.3
}
```

- `analysis.kind` is one of `kpi`, `trend`, `comparison`, `root_cause`, or
  `unsupported` (the question's type has no deterministic analyzer yet; the executed
  query's own rows are still returned in `queries`, with no computed analysis or
  chart). Only the field matching `kind` is populated; the others are `null`.
- A `root_cause` question may issue more than one SQL query (the primary trend, plus
  up to `max_queries - 1` per-dimension breakdown queries) — `queries` lists every one
  actually run, each validated and executed exactly as `/api/v1/sql/execute` would.
- `chart` is `null` when no chart could be built for this result; a plain-English
  reason is then appended to `limitations` (for example, too few trend points for a
  line chart) — except for `kind="unsupported"`, whose own "no analyzer available"
  limitation already explains the absence.
- Numeric values (`analysis.*.value`, chart `points[].value`, etc.) are always JSON
  numbers. Raw query rows in `queries[].result.rows` preserve a PostgreSQL `NUMERIC`
  column's full decimal precision by serializing it as a JSON string (for example
  `"6065800.28"`), not a native JSON number — see
  [Important implementation details](../README.md#important-implementation-details)
  in the root README.
- Errors: every error already defined for `/api/v1/sql/execute`, plus
  `analysis_truncated_result`, `analysis_insufficient_data`, and
  `analysis_incompatible` when the executed result can't support the requested
  analysis (see Errors below).

## Dashboards

Full design, limits, and ordering/position behavior: `docs/dashboards.md`. In brief:

- A dashboard is a name plus an ordered list of widgets; a widget is a saved
  **question**, never a stored result — opening a dashboard re-runs every widget's
  question live through `POST /api/v1/analysis/execute`.
- Limits: at most 50 dashboards, and 20 widgets per dashboard. Both are enforced as a
  `400 bad_request` (not a dedicated error code) — `"The maximum of 50 dashboards
  already exists."` / `"This dashboard already has the maximum of 20 widgets."`
- Field limits (rejected as `422 request_validation_error` before any handler runs):
  dashboard `name` and widget `title` are 1-120 characters; widget `question` is
  1-500 characters; every one of these is stripped of surrounding whitespace and
  rejected if empty or whitespace-only.
- `PATCH .../widgets/{widget_id}` changes `title`, `question`, and/or `position` —
  at least one field is required. A `position` change reorders the widget among its
  dashboard's others (every widget is renumbered to a contiguous, 0-based sequence);
  an out-of-range target position is clamped to the first/last slot rather than
  rejected.
- Deleting a dashboard deletes all of its widgets (cascades at the database level).
  Removing one widget renumbers the remaining widgets to close the gap.
- A widget id that exists but belongs to a different dashboard is treated as
  `404 not_found`, the same as an unknown widget id.
- No authentication: dashboards are shared, single-tenant records — see
  [Known limitations](../README.md#known-limitations) in the root README.

```json
// POST /api/v1/dashboards/7/widgets  (request)
{"title": "Monthly revenue", "question": "Revenue by month in 2026"}
```

```json
// response (200)
{"id": 12, "position": 2, "title": "Monthly revenue", "question": "Revenue by month in 2026",
 "created_at": "2026-10-19T00:00:00Z"}
```

## Errors

Every error uses one envelope:

```json
{"error": {"code": "not_found", "message": "Table 'nope' does not exist.",
           "details": null, "request_id": "9f0c..."}}
```

| Status | Code | When |
|---|---|---|
| 404 | `not_found` | Unknown table. |
| 422 | `request_validation_error` | Invalid parameter, such as `limit=0`. |
| 503 | `service_unavailable` | The database has no tables yet, or cannot be read. |
| 503 | `llm_not_configured` / `llm_unavailable` | No API key, or the model cannot be reached. |
| 429 | `llm_rate_limited` | The provider's quota or rate limit was reached (after retries). |
| 502 | `llm_invalid_output` / `llm_request_rejected` / `llm_error` | The model's answer or the request failed. See `docs/llm-gateway.md`. |
| 400 | `bad_request` | An empty question was sent to `/api/v1/sql/generate` or `/api/v1/sql/execute`. |
| 400 | `sql_syntax_error` / `sql_multiple_statements` / `sql_statement_not_allowed` | The generated SQL failed AST parsing or the statement allow-list (Checkpoint 8A). |
| 400 | `sql_schema_error` / `sql_unknown_table` / `sql_unknown_column` | The generated SQL referenced a table/column not in the live schema (Checkpoint 8B). |
| 400 | `sql_explain_error` | The database rejected the generated SQL when asked to plan it (Checkpoint 8C). |
| 400 | `sql_validation_exhausted` | `/api/v1/sql/execute` only: every attempt (1 initial + up to `SQL_MAX_RETRIES` retries) was rejected. `details.attempts` holds the full retry history (Checkpoint 8D). |
| 400 | `sql_execution_error` | `/api/v1/sql/execute` only: the database rejected the validated SQL when actually run (Checkpoint 8E). |
| 400 | `sql_execution_timeout` | `/api/v1/sql/execute` only: the query did not finish within `SQL_TIMEOUT_SECONDS` (Checkpoint 8E). |
| 400 | `analysis_truncated_result` | `/api/v1/analysis/execute` only: the query result was capped by `SQL_ROW_LIMIT`, so an aggregate over it could be wrong; never computed anyway. |
| 400 | `analysis_insufficient_data` | `/api/v1/analysis/execute` only: not enough usable data for the requested analysis (empty result, a required column missing or non-numeric, too few periods/values, a zero denominator, etc.). |
| 400 | `analysis_incompatible` | `/api/v1/analysis/execute` only: the executed result's shape doesn't match what the analysis needs (for example a comparison that didn't return exactly 2 rows, or an unparseable/duplicate period). |
| 400 | `bad_request` | Also used by the dashboard endpoints once a limit (50 dashboards, 20 widgets per dashboard) is already reached. |
| 404 | `not_found` | Also used for an unknown dashboard or widget id. |
| 500 | `internal_error` | Unexpected failure. Details are logged, never returned. |
