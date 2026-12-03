# AI Business Analyst Assistant

A production-inspired, portfolio-grade AI analytics application demonstrating
natural-language data querying, safe Text-to-SQL, automated analysis,
visualization, and saved dashboards.

> **Status:** under active development, built phase by phase. Phases 1-11 are
> complete. Ask a business question in plain English and the assistant turns it
> into a structured intent, a validated, read-only SQL query, a deterministic
> analysis (KPI, trend, comparison, multi-KPI, or multi-query root-cause), and — where one
> applies — a chart, via `POST /api/v1/analysis/execute`. Results can be saved to a
> dashboard and re-run live every time the dashboard is opened. Conversation memory
> (Phase 12), a dedicated automated evaluation framework (Phase 13), and
> Docker/deployment tooling (Phase 15) are not yet built. Automated testing and
> documentation (Phases 14 and 16) are an ongoing, every-phase practice rather than a
> single step at the end — see the roadmap below for what each phase still has left.

## Features

- **Ask questions in plain English** — the chat page answers with a computed
  value or table, a chart, and the SQL that produced it (never shown as a raw
  text-to-SQL proposal only: the query is validated and actually run).
- **SQL safety by construction** — every generated query is parsed with
  SQLGlot, checked against the live, discovered schema, planned with
  `EXPLAIN`, retried with the exact validation error fed back to the model on
  failure, and finally run on a dedicated read-only database connection with a
  row limit and a timeout. Nothing the model writes is ever executed without
  passing every one of these checks first.
- **Deterministic analysis, not LLM arithmetic** — KPIs, trends, comparisons,
  multi-KPI calculations, and a multi-query root-cause workflow are all plain
  Python over the rows a validated query actually returned. The LLM never computes a number.
- **Multi-KPI analysis** — ask for multiple business metrics in one question,
  such as total revenue, total profit, and profit margin. Each KPI is verified
  independently against the validated SQL. Supported ratios include
  `SUM(a) / SUM(b)`, `SUM(a) * 1.0 / SUM(b)`, and
  `(SUM(a) / SUM(b)) * 100`. Percentage-scaled ratios are normalized before
  being returned, and different KPI units are displayed separately rather
  than combined into one chart.
- **Charts built from the same validated numbers** — a chart is always a
  reshaping of an analysis result that was already computed and validated;
  when one can't be built honestly, the response says why instead of
  showing one.
- **Dashboards** — save a chat answer's question as a titled widget on a new
  or existing dashboard; every widget's saved question is re-run live each
  time the dashboard is opened, so a dashboard never shows a stale result.
- **PostgreSQL or SQLite** — SQLite by default; PostgreSQL is supported and
  has been verified end-to-end against a live instance (see
  [Important implementation details](#important-implementation-details)).

## Roadmap

| Phase | Title | Status |
|---|---|---|
| 1 | Requirements, Architecture and Roadmap | Done |
| 2 | Project Setup | Done |
| 3 | Database Design and Seed Data | Done |
| 4 | Backend API and Schema Discovery | Done |
| 5 | Frontend Setup | Done |
| 6 | LLM Gateway and AI Integration | Done |
| 7 | Text-to-SQL Generation | Done |
| 8 | SQL Validation and Retry | Done |
| 9 | Analysis and Root-Cause Engine | Done (incl. Post-9D correctness-fix checkpoint) |
| 10 | Visualization | Done (chart generation + frontend results integration) |
| 11 | Dashboard | Done (CRUD, widgets, "Add to dashboard" from chat; integration-audited in 11H, incl. a live-PostgreSQL `Decimal`-handling fix) |
| 12 | Conversation Memory | Planned |
| 13 | Evaluation Framework | Planned |
| 14 | Testing | Ongoing (see [Testing](#testing)) — a dedicated phase for additional coverage remains planned |
| 15 | Docker and Deployment | Planned |
| 16 | Documentation and GitHub Portfolio Preparation | Ongoing (this document and `docs/` are kept current each phase; a final portfolio pass remains planned) |

See [frontend/README.md](frontend/README.md) for the interface,
[docs/architecture.md](docs/architecture.md) for the architecture,
[docs/database-design.md](docs/database-design.md) for the database,
[docs/api.md](docs/api.md) for the API,
[docs/llm-gateway.md](docs/llm-gateway.md) for the LLM layer,
[docs/text-to-sql.md](docs/text-to-sql.md) for Text-to-SQL generation,
[docs/visualization.md](docs/visualization.md) for analysis and chart generation, and
[docs/dashboards.md](docs/dashboards.md) for saved dashboards.

## Quick start

Requires Python 3.12.

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1

# 2. Install the project with development tools
pip install -e ".[dev]"

# 3. Create a local configuration file and add your Gemini API key
#    (get one in Google AI Studio; or set LLM_PROVIDER=ollama to use a local model)
cp .env.example .env                 # Windows PowerShell: Copy-Item .env.example .env
#    then edit .env and set GEMINI_API_KEY=...

# 4. Create the database and load the sample retail dataset
python -m backend.database.seeding --reset

# 5. Check the model connection (optional, uses a few tokens)
python -m backend.llm check
python -m backend.llm sql "Top 5 products by revenue"   # proposes SQL; never runs it

# 6. Run the API
uvicorn backend.main:create_app --factory --reload
```

In a second terminal, start the interface (requires Node.js 22 or newer):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The **Chat** page answers a business question directly —
a computed answer, a results table, a chart where one applies, and the validated SQL
behind it — and lets you save any answered question to a dashboard. The **Dashboards**
page lists, creates, renames, and deletes dashboards; opening one re-runs every saved
widget live. The **Schema Explorer** page browses the live database.

Open http://127.0.0.1:8000/health for the health check and
http://127.0.0.1:8000/docs for the interactive API docs.

### Optional: PostgreSQL instead of SQLite

SQLite is the default and needs no setup. To point the app at PostgreSQL instead:

```bash
pip install -e ".[dev,postgres]"
# then set, in .env:
# DATABASE_URL=postgresql+psycopg://user:password@host:5432/dbname
alembic upgrade head                       # create the schema
python -m backend.database.seeding --reset # create the schema and load the sample data
```

This path has been verified against a live PostgreSQL 16 database, including the
numeric-precision behavior described in
[Important implementation details](#important-implementation-details).

## Testing

```bash
pytest                                        # backend tests
ruff check . && ruff format --check .         # backend lint and formatting
mypy .                                        # backend strict type checking
pre-commit install                            # run the checks above on every commit

cd frontend
npm test                                      # frontend tests (Vitest + Testing Library)
npm run typecheck                             # TypeScript, no emit
npm run lint                                  # ESLint
npm run format:check                          # Prettier
npm run build                                 # typecheck, then build to dist/
```

- **Automated tests only.** Backend and frontend suites above are component/integration
  tests (pytest against a real SQLite database by default; Vitest + Testing Library's
  jsdom DOM for the frontend). There is no browser-based end-to-end suite
  (no Playwright/Cypress) configured in this project — see
  [Known limitations](#known-limitations).
- **PostgreSQL integration verification** is manual, not part of the default `pytest`
  run (the suite runs entirely against SQLite by default so it needs no external
  database). To verify against a real PostgreSQL instance: install the `postgres`
  extra, point `DATABASE_URL` at it, run `alembic upgrade head`, and exercise the app
  (for example via `uvicorn` and the frontend, or `fastapi.testclient.TestClient`
  against `backend.main.create_app`) — this is how the Phase 11H `Decimal`-handling fix
  below was verified.
- A model-backed test (`python -m backend.llm check`, or any live question through the
  running app) costs a small amount of API quota.

## Configuration

Environment variables (see `.env.example`):

| Variable | Default | Description |
|---|---|---|
| `APP_NAME` | `AI Business Analyst Assistant` | Service name shown in the API docs and `/health` |
| `ENVIRONMENT` | `development` | `development`, `testing` or `production` |
| `LOG_LEVEL` | `INFO` | Standard Python log level |
| `LOG_JSON` | `false` | Emit one JSON object per log line |
| `DATABASE_URL` | `sqlite:///./datasets/retail.db` | SQLAlchemy URL of the retail database. A PostgreSQL URL (`postgresql+psycopg://...`) works after `pip install -e ".[postgres]"` — see [Quick start](#optional-postgresql-instead-of-sqlite). |
| `CORS_ORIGINS` | `["http://localhost:5173"]` | JSON list of allowed browser origins |
| `SQL_MAX_RETRIES` | `3` | SQL-generation retries on validation failure (1 initial attempt + this many = max total; see `backend/sql_safety`) |
| `SQL_ROW_LIMIT` | `1000` | Max rows returned by a query; more than this sets `truncated` on the result |
| `SQL_TIMEOUT_SECONDS` | `10` | Wall-clock budget for executing one query |
| `ANALYSIS_MAX_QUERIES` | `4` | Max SQL queries a root-cause question may issue (1 primary + up to this many minus 1 breakdown queries) |
| `LLM_PROVIDER` | `gemini` | `gemini` or `ollama` |
| `GEMINI_API_KEY` | (empty) | Secret. Required for Gemini. Never logged or returned by the API. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model name |
| `OLLAMA_MODEL` | `llama3.2` | Local model name (needs `pip install -e ".[ollama]"` and a running Ollama) |

Required: `DATABASE_URL` only if you want something other than the SQLite default;
`GEMINI_API_KEY` only if `LLM_PROVIDER=gemini` (the default) — the app starts without
it, but any model call then fails with `llm_not_configured`. Everything else has a
working default. More LLM settings (temperature, timeout, retries, pacing, response
cache) and Ollama-specific options are documented in `.env.example` and
`docs/llm-gateway.md`.

## Database

A synthetic retail database (9 business tables plus 2 app-internal dashboard tables,
about 27,000 sales lines over 20 months) with business patterns planted for the
assistant to discover.

- [datasets/DATA_DICTIONARY.md](datasets/DATA_DICTIONARY.md): tables, columns and business definitions
- [docs/database-design.md](docs/database-design.md): ER diagram, constraints, indexes and design decisions
- [datasets/PATTERNS.md](datasets/PATTERNS.md): the planted patterns (ground truth, never shown to users)

```bash
alembic upgrade head                       # create the schema only
python -m backend.database.seeding --reset # create the schema and reload the data
```

The two dashboard tables (`dashboards`, `dashboard_widgets`) hold this app's own saved
widgets, not retail data; they are created by the same migration and are excluded from
schema discovery (`GET /api/v1/schema`) and from what the LLM sees.

## Important implementation details

- **PostgreSQL `Decimal` vs. SQLite `float`.** The read-only analysis pipeline executes
  already-validated SQL as raw driver text, not through typed SQLAlchemy columns, so a
  numeric column's Python type is whatever the configured database driver returns:
  SQLite's driver returns a plain `float`; PostgreSQL's (`psycopg`) returns
  `decimal.Decimal` for `NUMERIC`/`DECIMAL` columns. `Decimal` is deliberately not a
  subtype of `numbers.Real`, so the analysis layer's numeric-value checks accept
  `int`, `float`, and `Decimal` explicitly (`backend/analysis/validation.py`'s
  `extract_numeric_value()`), converting to `float` once, at extraction — the same
  point an `int` was already converted — matching this project's existing
  `float`-typed response schemas. This was found and fixed in Phase 11H via a live
  PostgreSQL verification run (the project's otherwise-SQLite-only test suite could not
  have caught it).
- **Multi-KPI SQL verification and ratio handling.** A lookup question with multiple
  requested metrics takes a separate multi-KPI path. Each metric is checked against
  the validated SQL AST instead of trusting the model's description of the calculation.
  Plain `SUM`, `AVG`, `COUNT`, `MIN`, and `MAX` aggregations over one direct column
  are supported. Ratio metrics are accepted only when both numerator and denominator
  are verifiable `SUM` expressions over direct column references. Supported forms are
  `SUM(a) / SUM(b)`, `SUM(a) * 1.0 / SUM(b)`, and
  `(SUM(a) / SUM(b)) * 100`. When SQL scales the ratio by 100, the backend divides
  the returned value by 100 so the frontend receives a decimal ratio. For example,
  a SQL result of `21.03594482342567` becomes `0.2103594482342567`, which the
  frontend displays as `21.04%`. Revenue and profit KPIs are formatted as USD
  currency with two decimal places. Other numeric KPIs use the standard number
  formatter. Since different KPIs may have different units, multi-KPI results are
  displayed separately and are not combined into one chart. Unsupported or ambiguous
  expressions, duplicate metric columns, or a result with more than one row are
  rejected rather than labelled by guesswork.
- **SQL dialect normalization for SQLGlot.** SQLAlchemy's `engine.dialect.name` is
  `"postgresql"`; SQLGlot's own dialect name for the same database is `"postgres"`.
  Passing the SQLAlchemy name straight into SQLGlot raises a bare `ValueError` (not a
  `SqlglotError`), which was invisible under SQLite (both ecosystems agree on
  `"sqlite"`) until exercised against a live PostgreSQL database. Fixed by
  `backend/sql_safety/dialects.py`'s `to_sqlglot_dialect()`, used wherever a dialect
  name is passed to SQLGlot (`ast_validator.py`, `schema_validator.py`).
- **Read-only execution and schema validation** are defense in depth, not a single
  check: SQLGlot AST parsing and a statement allow-list, schema validation against the
  live, discovered schema, `EXPLAIN`, and finally execution on a dedicated read-only
  database connection (SQLite: `PRAGMA query_only=ON`; PostgreSQL: a read-only
  transaction) with its own row limit and timeout. See `docs/api.md` and
  `backend/sql_safety/README.md`.
- **Single-tenant, no authentication.** The application has no login and no per-user
  concept. Dashboards are a single, shared set of records — see
  [Known limitations](#known-limitations).

## Known limitations

- **No authentication or per-user dashboard isolation.** Every dashboard is a shared,
  single-tenant record (`backend/models/dashboard.py`); there is no login, no owner
  column, and no way to scope dashboards to a user. Anyone who can reach the API can
  read, rename, or delete any dashboard.
- **No browser/E2E test suite is configured in this project.** Automated coverage is
  component/integration-level (pytest, Vitest + Testing Library); no Playwright or
  Cypress configuration, dependency, or test directory exists here. See
  [Testing](#testing).
- **PostgreSQL verification is manual**, not part of the default `pytest` run — see
  [Testing](#testing).
- **Dashboard limits:** at most 50 dashboards and 20 widgets per dashboard
  (`backend/dashboards/service.py`); both are enforced with a `400 bad_request`, not a
  distinct error code. See `docs/dashboards.md`.
- **Conversation memory, an automated evaluation framework, Docker/deployment, and a
  final documentation/portfolio pass are not yet built** (Phases 12, 13, 15, and the
  remainder of 16 in the roadmap above).