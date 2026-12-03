# Architecture

AI Business Analyst Assistant is a production-inspired, portfolio-grade AI
analytics application. The LLM is one component of the system; it never talks
to the database directly, and it never computes a number shown to the user.

## Request flow

```
React Frontend
      |  REST (fetch)
FastAPI (routers, schemas, middleware)
      |
SqlExecutionPipeline                  backend/agents/sql_execution_pipeline.py
      |
 1. Intent / QuerySpec        LLM call 1: question -> structured QuerySpec
 2. Schema Retrieval          discovered schema -> compact prompt context (cached)
 3. SQL Generator             LLM call 2 (+ retries): QuerySpec -> {sql, assumptions, explanation}
 4. SQLGlot Validator         parse -> statement allow-list -> schema check -> EXPLAIN
      '-- on failure: retry (1 initial attempt + up to SQL_MAX_RETRIES more,
                       the exact validation error fed back to the model each time)
 5. Read-only Database Executor   dedicated read-only connection, row limit, timeout
      |
      | SqlExecuteResponse (question, query_spec, sql, result, timings)
      |
AnalysisService.run()                 backend/analysis/service.py (POST /api/v1/analysis/execute only)
      |
 6. Deterministic Analysis     KPI, trend (+ outliers), comparison, or multi-query
                                root-cause (re-issues stages 1-5 for each follow-up query)
 7. Chart Builder               backend/visualization/builder.py; reshapes the analysis
                                result already computed in step 6 - no new query, no LLM call
      |
AnalysisResponse (question, query_spec, analysis, chart, queries, limitations, timings)
```

`POST /api/v1/sql/generate` and `POST /api/v1/sql/execute` stop after stage 5 (they
propose or run SQL, but perform no analysis). `POST /api/v1/analysis/execute` runs the
full flow above and is what the chat UI calls. The LLM is used only in stages 1 and 3;
every later stage is plain, deterministic Python.

Saved dashboards (`backend/dashboards/`) sit beside this flow, not inside it: a
dashboard stores a widget's title and question text only (never a query result, chart,
or SQL) and re-runs the saved question through the same, unmodified
`POST /api/v1/analysis/execute` live, every time the dashboard is opened — see
`docs/dashboards.md`.

## Layering rules

- `api` depends on `services` (and, for dashboards, `backend.dashboards.service`
  directly); nothing depends on `api`.
- `services`/`agents` orchestrate `analysis`, `visualization`, `sql_safety`, and
  `repositories`.
- `agents` call the LLM only through the `llm` gateway interface.
- `dashboards` is a self-contained CRUD module: it never calls the LLM, the SQL-safety
  layer, or the analysis engine — re-running a saved widget's question is a frontend
  concern that calls `POST /api/v1/analysis/execute` directly.
- `schemas` and `core` are shared and depend on nothing else in the project.

## Guarantees the design is built around

- **SQL safety:** defense in depth, with SQLGlot AST validation, schema checks,
  `EXPLAIN`, up to `SQL_MAX_RETRIES` retries after the initial attempt (4 attempts
  total, by default) and read-only execution on a dedicated database connection.
- **Data provenance:** every number in a response comes from a SQL result or a
  deterministic calculation, never from the LLM.
- **Explainability:** each analysis response carries the SQL, execution status, rows
  analyzed, metrics calculated, and chart spec (or a plain-English reason there isn't
  one).

The LLM sits behind a gateway (`docs/llm-gateway.md`) that adds retries, pacing and
caching. Intent extraction and SQL generation are the Text-to-SQL pipeline
(`docs/text-to-sql.md`); SQL validation/retry and read-only execution are the SQL
safety layer (`backend/sql_safety/README.md`, `backend/agents/README.md`);
deterministic analysis and chart generation are `docs/visualization.md`; saved
dashboards are `docs/dashboards.md`. The React frontend talks to the API through one
client and proxies `/api` and `/health` in development (`frontend/README.md`).

## Not yet built

Conversation memory (patching a stored `QuerySpec` from a follow-up question such as
"only Electronics"), an automated evaluation framework, and Docker/deployment tooling
are planned (see the roadmap in the root `README.md`) but not implemented — nothing in
the current request flow depends on them.
