# Text-to-SQL generation (Phase 7)

Turns a business question into a proposed SQL query. This covers pipeline stages 1
through 3 (intent, schema retrieval, SQL generation). **The SQL is never executed
here** — validation (SQLGlot, schema checks, EXPLAIN, retry) and safe execution are
built in Phase 8.

```
question
   │
   ▼
IntentExtractor  ──► QuerySpec        (structured LLM call 1; schema-grounded)
   │
   ▼
SqlGenerator     ──► SqlGeneration    (structured LLM call 2; schema + QuerySpec)
   │
   ▼
TextToSqlResponse (question, query_spec, sql, assumptions, explanation, timings)
```

Both calls go through the LLM gateway from Phase 6, so they get retries, pacing and
(at temperature 0) caching for free.

## QuerySpec

The auditable interpretation of the question (`backend/schemas/query_spec.py`):

```json
{
  "metric": "revenue",
  "dimensions": ["category"],
  "filters": [{"field": "region", "operator": "=", "value": "West"}],
  "time_range": "2026",
  "question_type": "ranking",
  "assumptions": ["Interpreted 2026 as the full calendar year within the data window"]
}
```

`question_type` is one of `lookup`, `comparison`, `ranking`, `trend`, `root_cause`,
`other`. It doesn't yet change how SQL is generated, but the analysis engine (Phase 9)
uses it to choose a metric calculation, and `root_cause` questions route to the
dedicated root-cause workflow there.

Storing this as a separate stage — rather than asking one prompt for SQL directly —
is what makes conversation memory possible in Phase 12: "Only Electronics" can patch
a stored `QuerySpec` (add a filter) instead of being interpreted as an unrelated
question.

## Grounding

Both prompts receive the live schema as text (`SchemaService.prompt_context()` from
Phase 4), including column comments and CHECK constraints, so the model sees real
table and column names, foreign keys, and allowed values such as
`segment IN ('Consumer', 'Corporate', 'Small Business')` — not a static description
that could drift from the database.

## Dates

Relative dates ("this month", "last quarter") resolve against the dataset's last day
(`backend/agents/pipeline.py:DATASET_TODAY`, taken from the seed generator's
`SeedConfig().end_date`), not the system clock. This is the Phase 1 assumption that
keeps demos and the evaluation suite reproducible regardless of when they're run.

## API

`POST /api/v1/sql/generate`

```json
// request
{"question": "Top categories by revenue in West in 2026"}
```

```json
// response (200)
{
  "question": "Top categories by revenue in West in 2026",
  "query_spec": { "...": "..." },
  "sql": "SELECT c.name, SUM(s.revenue) AS revenue FROM sales s JOIN ... GROUP BY c.name ORDER BY revenue DESC",
  "assumptions": ["Interpreted 2026 as the full calendar year within the data window"],
  "explanation": "Revenue by category for West region customers in 2026.",
  "dialect": "sqlite",
  "provider": "gemini",
  "model": "gemini-2.5-flash",
  "intent_latency_ms": 410.2,
  "sql_latency_ms": 530.7,
  "total_latency_ms": 941.0
}
```

Makes two model calls. Errors use the standard envelope: `400 bad_request` for an
empty question, `503 service_unavailable` if the database has no tables yet, and the
LLM error codes from Phase 6 (`llm_rate_limited`, `llm_not_configured`,
`llm_unavailable`, `llm_invalid_output`) for anything the model call raises.

## Command line

```bash
python -m backend.llm intent "Top 5 products by revenue"   # QuerySpec only
python -m backend.llm sql "Top 5 products by revenue"      # QuerySpec, then SQL — prints both, runs neither
```

## What Phase 8 adds on top

This phase trusts the model's SQL as text — `POST /api/v1/sql/generate` above still
works exactly this way, and its `sql` is a proposal to read, never to run. Phase 8
parses that proposal with SQLGlot, rejects anything that isn't a single
`SELECT`/`WITH ... SELECT`, checks every table and column against the discovered
schema, and runs `EXPLAIN` (Checkpoints 8A-8C); on failure it retries with the exact
error fed back to the model — 1 initial attempt plus up to `SQL_MAX_RETRIES` (default
3) more, 4 attempts total by default — and only once a query passes does it execute,
read-only, with a timeout and a row limit (Checkpoint 8E). This whole flow is wired
into its own endpoint, `POST /api/v1/sql/execute` (Checkpoint 8F), which actually
answers the question rather than only proposing SQL for it; see `docs/api.md` for its
request/response shape and error codes.
