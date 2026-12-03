# backend/sql_safety

SQLGlot-based validation of generated SQL.

| File | Purpose |
|---|---|
| `ast_validator.py` | `parse_single_select()` — parses SQL with SQLGlot and allows through exactly one `SELECT` (optionally with a `WITH` clause), classifying by AST node type rather than keyword matching. |
| `schema_validator.py` | `validate_schema()` — checks every table and column the statement references actually exists in the live, discovered `DatabaseSchema`, using SQLGlot's qualifier for column resolution and an explicit table-existence check. |
| `explain_validator.py` | `run_explain()` — asks the real database to plan the statement (`EXPLAIN QUERY PLAN` on SQLite, `EXPLAIN` on Postgres) without returning rows, catching failures only the database itself knows about (e.g. an unsupported function). |
| `errors.py` | `SqlSafetyError` and its subclasses (`SqlSyntaxError`, `SqlMultipleStatementsError`, `SqlStatementNotAllowedError`, `SqlSchemaError`, `SqlUnknownTableError`, `SqlUnknownColumnError`, `SqlExplainError`, `SqlValidationExhaustedError`, `SqlExecutionError`, `SqlExecutionTimeoutError`) — all `AppError`s, so the API returns the standard JSON error envelope. |
| `read_only_engine.py` | `create_read_only_engine()` — a dedicated `Engine`, separate from the application's normal one, that refuses writes at the driver/session level (SQLite `PRAGMA query_only=ON`; PostgreSQL's `postgresql_readonly` execution option). `execute_read_only()` — runs an already-validated statement under that engine, capping rows at `settings.sql_row_limit` (reporting `truncated` when more were available) and enforcing `settings.sql_timeout_seconds` as a wall-clock budget, returning an `ExecutionResult`. |
| `dialects.py` | `to_sqlglot_dialect()` — translates a SQLAlchemy `engine.dialect.name` (`"postgresql"`, `"sqlite"`) into SQLGlot's own dialect name (`"postgres"`, `"sqlite"`) before it is passed to SQLGlot (Phase 11H fix). |

The retry loop that calls the three validators above is `backend.agents.sql_validation.SqlValidationPipeline`
(Checkpoint 8D), not part of this package — this package only classifies one SQL statement at
a time. `read_only_engine.py` (Checkpoint 8E) is the separate execution stage that runs a
statement only after it has already passed every validator here; it does not re-validate
anything and is not called by the retry loop.

Retry semantics (unchanged by Checkpoint 8E): 1 initial SQL-generation attempt + up to
`settings.sql_max_retries` (default 3) further attempts = a maximum of 4 attempts in total. If
every attempt is rejected, `SqlValidationExhaustedError.details["attempts"]` carries the full,
structured retry history (attempt number, rejected SQL, error code, error message — no model
reasoning).

Execution safety is two independent layers, so a statement that somehow reached this stage
unvalidated still cannot modify data or run unbounded: (1) database-level read-only enforcement
(`create_read_only_engine`), and (2) application-level row and time limits
(`execute_read_only`). Both the SQLite and PostgreSQL paths have been exercised against a
running database — PostgreSQL via a live, manual verification run in Phase 11H (not part of
the default `pytest` run, which is SQLite-only; see the root `README.md`'s "Testing" section).

`dialects.py`'s `to_sqlglot_dialect()` translates a SQLAlchemy engine dialect name
(`"postgresql"`) into SQLGlot's own name for the same database (`"postgres"`) before it
reaches `ast_validator.py` or `schema_validator.py` — SQLGlot raises a bare `ValueError`
(not a `SqlglotError`) on the untranslated name, a defect invisible under SQLite (both
ecosystems agree on `"sqlite"`) that Phase 11H's live-PostgreSQL verification caught and
fixed. See the root `README.md`'s "Important implementation details".

**Status:** Checkpoints 8A–8E implemented (AST parsing + statement allow-list, schema validation,
EXPLAIN validation, retry with feedback, read-only safe execution). PostgreSQL dialect handling
fixed and verified in Phase 11H.
