"""Saved-dashboard CRUD endpoints (Phase 11, Step 11C).

Every handler here is a thin pass-through to ``DashboardService``
(``backend.dashboards.service``, Phase 11B) - no CRUD logic, limit
enforcement, or ordering/position handling is duplicated here. Not-found and
limit-exceeded errors are the ``NotFoundError``/``BadRequestError`` the
service already raises, picked up by the application's existing ``AppError``
handler (``backend/middleware/error_handlers.py``) like every other
endpoint's errors; an invalid request body (empty/too-long name, title, or
question) is rejected by the Phase 11B Pydantic schemas before a handler
below ever runs, surfacing as the standard ``request_validation_error``
(422) - the same mechanism every other endpoint's request body validation
already uses.

No endpoint here runs a widget's saved ``question`` through the analysis
pipeline - that is a frontend concern (Phase 11F), which calls the existing,
unmodified ``POST /api/v1/analysis/execute`` directly for each widget.
"""

from fastapi import APIRouter, status

from backend.api.dependencies import DashboardServiceDep
from backend.schemas.dashboard import (
    DashboardCreate,
    DashboardDetail,
    DashboardRename,
    DashboardSummary,
    DashboardWidgetOut,
    WidgetCreate,
    WidgetUpdate,
)

router = APIRouter(prefix="/api/v1/dashboards", tags=["dashboards"])


@router.post("", response_model=DashboardSummary, summary="Create a dashboard")
def create_dashboard(payload: DashboardCreate, service: DashboardServiceDep) -> DashboardSummary:
    """Create a new, empty dashboard. 400 ``bad_request`` once 50 dashboards already exist."""
    return service.create_dashboard(payload)


@router.get("", response_model=list[DashboardSummary], summary="List dashboards")
def list_dashboards(service: DashboardServiceDep) -> list[DashboardSummary]:
    """Every dashboard, with its widget count and timestamps - no widget detail."""
    return service.list_dashboards()


@router.get("/{dashboard_id}", response_model=DashboardDetail, summary="Get a dashboard's widgets")
def get_dashboard(dashboard_id: int, service: DashboardServiceDep) -> DashboardDetail:
    """A dashboard's widgets, in display order. 404 ``not_found`` for an unknown id."""
    return service.get_dashboard(dashboard_id)


@router.patch("/{dashboard_id}", response_model=DashboardSummary, summary="Rename a dashboard")
def rename_dashboard(
    dashboard_id: int, payload: DashboardRename, service: DashboardServiceDep
) -> DashboardSummary:
    return service.rename_dashboard(dashboard_id, payload)


@router.delete(
    "/{dashboard_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a dashboard and its widgets",
)
def delete_dashboard(dashboard_id: int, service: DashboardServiceDep) -> None:
    """Deletes every widget on the dashboard too (cascades, see the Phase 11A model)."""
    service.delete_dashboard(dashboard_id)


@router.post("/{dashboard_id}/widgets", response_model=DashboardWidgetOut, summary="Add a widget")
def add_widget(
    dashboard_id: int, payload: WidgetCreate, service: DashboardServiceDep
) -> DashboardWidgetOut:
    """Appends after the dashboard's existing widgets. 400 once it already has 20."""
    return service.add_widget(dashboard_id, payload)


@router.patch(
    "/{dashboard_id}/widgets/{widget_id}",
    response_model=DashboardWidgetOut,
    summary="Update a widget's title, question, or position",
)
def update_widget(
    dashboard_id: int, widget_id: int, payload: WidgetUpdate, service: DashboardServiceDep
) -> DashboardWidgetOut:
    """A ``position`` change reorders the widget; the others are renumbered to stay contiguous."""
    return service.update_widget(dashboard_id, widget_id, payload)


@router.delete(
    "/{dashboard_id}/widgets/{widget_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Remove a widget",
)
def remove_widget(dashboard_id: int, widget_id: int, service: DashboardServiceDep) -> None:
    """The remaining widgets' positions are renumbered to stay a contiguous 0-based sequence."""
    service.remove_widget(dashboard_id, widget_id)
