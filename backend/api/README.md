# backend/api

HTTP layer: FastAPI routers and request dependencies.

| File | Purpose |
|---|---|
| `router.py` | Combines every router. |
| `health.py` | `GET /health`. |
| `schema.py` | Schema discovery and table preview endpoints under `/api/v1/schema`. |
| `llm.py` | `GET /api/v1/llm/status`, `POST /api/v1/llm/check`. |
| `sql.py` | `POST /api/v1/sql/generate` — proposes SQL for a question; never executes it. `POST /api/v1/sql/execute` (Phase 8, Checkpoint 8F) — validates the generated SQL (with retry) and runs it read-only, returning the rows. |
| `analysis.py` | `POST /api/v1/analysis/execute` (Phase 9, Checkpoint 9D) — runs the same pipeline as `sql/execute`, then one deterministic analyzer (KPI, trend, comparison, or root-cause) plus a chart, depending on the question's inferred type. |
| `dashboards.py` | `POST`/`GET`/`PATCH`/`DELETE /api/v1/dashboards[/{id}]` and the nested `/widgets[/{widget_id}]` routes (Phase 11, Step 11C) — thin pass-throughs to `DashboardService`; no CRUD logic here. |
| `dependencies.py` | Injects settings, the database engine, the read-only engine, and services from `app.state`, including `SqlExecutionPipelineDep` (Checkpoint 8F), `AnalysisServiceDep`, and `DashboardServiceDep`. |

Routes that touch the database directly with synchronous SQLAlchemy calls (e.g.
`schema.py`) are plain `def` functions, so FastAPI runs them in a thread pool and the
event loop is never blocked. LLM routes, and `sql.py`'s two routes, are `async def`,
since the pipelines they call make async LLM calls. `execute_sql` additionally calls
the Checkpoint 8E `execute_read_only` — itself synchronous — via `asyncio.to_thread`
inside `SqlExecutionPipeline.run` (see `backend/agents/README.md`), for the same
reason: a 10-second (default) blocking call must not run directly on the event loop.
See `docs/api.md`.

**Status:** Implemented in Phase 2 (health), Phase 4 (schema), Phase 6 (llm), Phase 7
(`sql/generate`), Phase 8, Checkpoint 8F (`sql/execute`), Phase 9, Checkpoint 9D
(`analysis/execute`), and Phase 11, Step 11C (`dashboards`).
