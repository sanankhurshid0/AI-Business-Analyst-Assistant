# Dashboards (Phase 11)

A dashboard is a named, ordered list of saved questions ("widgets") — nothing else.
A widget stores a **title and a question**, never a query result, SQL, or chart.
Opening a dashboard re-runs every widget's saved question live, through the
unmodified `POST /api/v1/analysis/execute` pipeline (Phase 8 SQL safety, Phase 9
analyzers, Phase 10 chart building), so a dashboard can never show a stale or
pre-computed answer.

```
Chat page: answer a question, then "Add to dashboard"
   │
   ▼
POST /api/v1/dashboards/{id}/widgets  {title, question}      (new or existing dashboard)
   │
   ▼
Dashboard detail page opens
   │
   ▼
for each widget: POST /api/v1/analysis/execute {question}    (independent, in parallel)
   │
   ▼
AnalysisResultView per widget (answer, table, chart, SQL) — same component the chat uses
```

## Data model

`backend/models/dashboard.py`:

- `Dashboard`: `id`, `name` (≤120 chars), `created_at`, `updated_at`.
- `DashboardWidget`: `id`, `dashboard_id` (FK, `ON DELETE CASCADE`), `position`
  (0-based, contiguous within a dashboard), `title` (≤120 chars), `question`
  (≤500 chars), `created_at`.

Both tables are created by the same Alembic migration as the retail schema, but are
**excluded** from schema discovery (`GET /api/v1/schema`, `EXCLUDED_TABLES` in
`backend/repositories/schema_repository.py`) and so are never visible to the LLM or
shown in the Schema Explorer — they are this application's own bookkeeping, not
retail data to query.

## Limits

Enforced by `backend/dashboards/service.py`, as a `400 bad_request` (not a dedicated
error code), inside the same transaction as the insert so two concurrent requests
near the limit cannot both succeed:

| Limit | Value |
|---|---|
| Dashboards | 50 |
| Widgets per dashboard | 20 |
| Dashboard `name` / widget `title` length | 1-120 characters |
| Widget `question` length | 1-500 characters |

Every string field is stripped of leading/trailing whitespace and rejected (as a
standard `422 request_validation_error`, before any handler runs) if empty or
whitespace-only after stripping.

## Ordering

A new widget is always appended after the dashboard's existing widgets — `position`
is not settable on create. To reorder, `PATCH` a widget with a new `position`:
every widget on that dashboard is renumbered to a contiguous 0-based sequence, and a
target position past the end is clamped to "last" rather than rejected (matching how
a drag-and-drop reorder normally behaves). Removing a widget closes the gap its
`position` leaves behind, the same way.

## Ownership and isolation

This application has no authentication (`backend/config/settings.py`), so there is no
per-user ownership. A dashboard is a shared, single-tenant record: anyone who can
reach the API can list, read, rename, or delete any dashboard. The one
ownership-shaped check that does exist is structural, not user-based: a widget
belongs to exactly one dashboard, so a widget id that is real but belongs to a
different dashboard is treated as `404 not_found`, the same as an unknown widget id
— it is never resolved against the wrong parent dashboard.

## API

See `docs/api.md`'s **Dashboards** section for the full endpoint list and
request/response examples.

## Frontend

- `frontend/src/store/dashboardStore.ts` — Zustand store: the dashboard list, the
  currently open dashboard's detail, and a per-widget analysis state keyed by widget
  id, so one widget's loading/error/success state never affects another's.
- `frontend/src/pages/DashboardsPage.tsx` — list, create, rename (inline), delete.
- `frontend/src/pages/DashboardDetailPage.tsx` — opens a dashboard and re-runs every
  widget's question independently (`AnalysisResultView` per widget); a widget that
  fails shows its own retry action without hiding the others' results.
- `frontend/src/components/dashboard/AddToDashboardDialog.tsx` — save a chat answer's
  question to a new or existing dashboard, opened from the chat page's
  "Add to dashboard" action (shown only for a supported, chart-or-analysis-bearing
  answer — never for an `unsupported` analysis or a system notice).

## What's out of scope

- No stored/cached analysis result, chart, or SQL — every open re-runs every widget
  live (an intentional design choice: a dashboard never shows stale data, at the cost
  of one API call per widget on every open).
- No dashboard sharing, export, or scheduled refresh.
- No per-user ownership (see **Ownership and isolation** above) — planned alongside
  authentication, not yet scheduled in the roadmap.
