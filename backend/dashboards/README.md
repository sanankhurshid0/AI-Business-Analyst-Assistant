# backend/dashboards

Ordinary SQLAlchemy ORM CRUD for saved dashboards (Phase 11). A dashboard is a named,
ordered list of saved questions — nothing else. See `docs/dashboards.md` for the full
design, limits, and API.

| File | Purpose |
|---|---|
| `service.py` | `DashboardService` — create/list/get/rename/delete a dashboard; add/update/remove a widget. Enforces the 50-dashboard / 20-widget-per-dashboard limits and keeps widget `position` a contiguous, 0-based sequence. Every write runs inside one transaction. |

This package never runs a saved `question` through the analysis pipeline, never
touches `SqlExecutionPipeline`, and never calls the LLM gateway — re-running a
widget's question live is a frontend concern (`frontend/src/pages/DashboardDetailPage.tsx`),
which calls the existing, unmodified `POST /api/v1/analysis/execute` directly. This
application has no authentication, so dashboards are shared, single-tenant records
with no per-user ownership (`backend/models/dashboard.py`).

**Status:** Implemented in Phase 11 (Steps 11A-11C: models, service, API). Integration-
audited end to end (including against a live PostgreSQL database) in Phase 11H.
