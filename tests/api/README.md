# tests/api

HTTP-level tests using FastAPI's TestClient.

| File | Covers |
|---|---|
| `test_health.py` | `GET /health`. |
| `test_schema_api.py` | Schema discovery and table preview endpoints. |
| `test_llm_api.py` | LLM status and connectivity-check endpoints. |
| `test_error_handling.py` | The unified error envelope (404, 405, 422, unexpected exceptions). |
| `test_sql_api.py` | `POST /api/v1/sql/generate` — the SQL is proposed but never executed, even when destructive. |
| `test_sql_execute_api.py` | `POST /api/v1/sql/execute` (Phase 8, Checkpoint 8F): a valid proposal is validated against the real schema, run read-only, and returns real rows from the seeded database; a rejected proposal is retried with the error fed back, and the corrected SQL is what actually runs; a proposal that never validates (1 initial + default 3 retries, all rejected) returns `sql_validation_exhausted` with the full retry history and never reaches the database; the row limit truncates a real over-limit result; the standard empty-question/validation-error/unmigrated-database/LLM-failure cases match `/generate`'s conventions; `/generate` and `/execute` are backed by independent pipelines and engines. |

Only the LLM is scripted in these tests (via `ScriptedProvider`) — SQL validation and
execution run for real against a migrated SQLite database, same as `tests/sql_safety`.

**Status:** Implemented in Phase 2 (health), Phase 4 (schema), Phase 6 (llm), Phase 7
(`sql/generate`) and Phase 8, Checkpoint 8F (`sql/execute`).
