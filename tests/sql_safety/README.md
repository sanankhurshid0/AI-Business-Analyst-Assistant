# tests/sql_safety

Security test matrix for the SQL validator.

| File | Covers |
|---|---|
| `test_ast_validator.py` | AST-based statement allow-list (Checkpoint 8A): SELECT/WITH accepted (including WHERE, JOIN, aggregation, CTE); INSERT/UPDATE/DELETE/DROP/ALTER/TRUNCATE/CREATE/GRANT/REVOKE rejected; multiple statements rejected; invalid syntax, empty, and comment-only input rejected; dangerous keywords inside string literals or quoted identifiers do not trigger false rejections. |
| `test_schema_validator.py` | Table/column existence validation (Checkpoint 8B): valid SELECT/star/join/aggregate/CTE accepted against a synthetic schema; unknown tables and columns (including inside a CTE and an ambiguous joined column) rejected; integration checks against the real discovered schema. |
| `test_explain_validator.py` | `EXPLAIN` validation (Checkpoint 8C): dialect-specific EXPLAIN syntax (SQLite vs. Postgres vs. fallback); valid queries against the real schema accepted; a function the database doesn't support (`STDDEV` on SQLite) rejected; a colon inside a string literal is not mistaken for a bind parameter. |
| `test_read_only_engine.py` | Read-only safe execution (Checkpoint 8E): `create_read_only_engine()` rejects INSERT/UPDATE/DELETE/DROP even called directly, independent of the 8A-8D validation chain, while a plain SELECT still works; `execute_read_only()` returns correct columns/rows/timing for a normal query and for an empty result; results under, at, and over the row limit are capped and `truncated` correctly; a deliberately slow query is interrupted and reported as `SqlExecutionTimeoutError`, a fast query under a generous timeout is unaffected, and a tight timeout on one call does not leak into the next; a non-timeout database error (e.g. an unknown table reaching this stage unvalidated) is reported as `SqlExecutionError`, distinct from a timeout. |

Retry-pipeline tests (Checkpoint 8D: `SqlValidationPipeline`, the `RetryAttempt`/`ValidatedSql`
schemas, and the retry-prompt wiring in `SqlGenerator`) live in `tests/unit/test_sql_validation.py`
and `tests/unit/test_agents.py`, next to the rest of the agent-layer tests, rather than here —
this directory covers the stateless, single-statement validators plus the execution layer
(`test_read_only_engine.py`), which is also stateless per call.

Only the SQLite path of `test_read_only_engine.py` runs against a real database in this
environment; no PostgreSQL server is available here to exercise the PostgreSQL code path.

**Status:** Checkpoints 8A–8C and 8E implemented here; 8D implemented in `tests/unit`.
