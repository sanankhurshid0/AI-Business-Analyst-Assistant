# backend/agents

Explicit pipeline stages and their orchestration. Plain Python, not a framework, so
each stage is independently testable — see `docs/text-to-sql.md`.

| File | Purpose |
|---|---|
| `intent.py` | `IntentExtractor` — stage 1: question → `QuerySpec` (structured LLM call). |
| `sql_generator.py` | `SqlGenerator` — stage 3: `QuerySpec` + schema → `SqlGeneration` proposal (structured LLM call). Accepts an optional `RetryAttempt` to switch to the retry prompt. |
| `pipeline.py` | `TextToSqlPipeline` — runs both stages against the live schema (stage 2) and times each one. |
| `sql_validation.py` | `SqlValidationPipeline` — stage 4: generates SQL, validates it through `backend.sql_safety` (Checkpoints 8A–8C), and retries with the rejection fed back to the model on failure, up to `settings.sql_max_retries`. |
| `sql_execution_pipeline.py` | `SqlExecutionPipeline` — stages 1, 2, 4 and 5 end to end: intent, the live schema, `SqlValidationPipeline`, then `backend.sql_safety.read_only_engine.execute_read_only` (Checkpoint 8E), run via `asyncio.to_thread` since it is a synchronous, blocking database call. Backs `POST /api/v1/sql/execute` (Checkpoint 8F). Does not reimplement any stage; it only sequences the existing ones and times each phase (`intent_latency_ms`, `validation_latency_ms`, `execution_latency_ms`). |

Deterministic analysis and root-cause (`backend.analysis`, including `RootCauseAnalyzer`,
which re-issues `SqlExecutionPipeline.run` for each follow-up query) were added in Phase 9;
see `backend/analysis/README.md`. Nothing in this package was changed to support it.

**Known limitation:** `SqlValidationPipeline.run`'s own `EXPLAIN` call (Checkpoint 8D) is
also synchronous and is *not* wrapped in `asyncio.to_thread` by `SqlExecutionPipeline` —
doing so would mean reaching into 8D's method rather than just how it is called, which is
out of scope for Checkpoint 8F. In practice `EXPLAIN` only plans a query (no rows are
read), so it is normally fast, but a pathological case could still briefly block the
event loop during a retry.

**Status:** Stages 1–3 implemented in Phase 7; stage 4 (`SqlValidationPipeline`) implemented
in Phase 8, Checkpoint 8D; the end-to-end orchestration (`SqlExecutionPipeline`, stage 5)
implemented in Checkpoint 8F.
