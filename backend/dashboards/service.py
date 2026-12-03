"""Ordinary SQLAlchemy ORM CRUD for saved dashboards (Phase 11, Step 11B).

A dashboard is a named, ordered list of saved questions - nothing else.
``DashboardService`` only creates, reads, updates, and deletes
``Dashboard``/``DashboardWidget`` rows (``backend.models.dashboard``); it
never runs a saved ``question`` through the analysis pipeline, never touches
``SqlExecutionPipeline``, and never calls the LLM gateway. Re-running a
widget's question is a frontend concern (Phase 11F), which calls the
existing, unmodified ``POST /api/v1/analysis/execute`` directly - this
service has no "run a widget" method by design.

This application has no authentication (see ``backend/config/settings.py``),
so there is no per-user ownership to check. The one ownership-shaped check
that *does* exist is structural: a widget belongs to exactly one dashboard,
so every widget lookup is scoped by ``(dashboard_id, widget_id)`` together -
a widget id that is real but belongs to a different dashboard is treated
exactly like an unknown widget id (``NotFoundError``), never silently
resolved against the wrong parent.

Every write (create, rename, delete, add/update/remove widget) runs inside
one ``session.begin()`` transaction: either every change in that call is
committed, or none of it is - a limit violation or a not-found error raised
partway through a method leaves no partial row behind.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from backend.core.exceptions import BadRequestError, NotFoundError
from backend.models.dashboard import Dashboard, DashboardWidget
from backend.schemas.dashboard import (
    DashboardCreate,
    DashboardDetail,
    DashboardRename,
    DashboardSummary,
    DashboardWidgetOut,
    WidgetCreate,
    WidgetUpdate,
)

DEFAULT_MAX_DASHBOARDS = 50
DEFAULT_MAX_WIDGETS_PER_DASHBOARD = 20


def _widget_out(widget: DashboardWidget) -> DashboardWidgetOut:
    return DashboardWidgetOut(
        id=widget.id,
        position=widget.position,
        title=widget.title,
        question=widget.question,
        created_at=widget.created_at,
    )


def _dashboard_summary(dashboard: Dashboard) -> DashboardSummary:
    return DashboardSummary(
        id=dashboard.id,
        name=dashboard.name,
        widget_count=len(dashboard.widgets),
        created_at=dashboard.created_at,
        updated_at=dashboard.updated_at,
    )


def _dashboard_detail(dashboard: Dashboard) -> DashboardDetail:
    return DashboardDetail(
        id=dashboard.id,
        name=dashboard.name,
        created_at=dashboard.created_at,
        updated_at=dashboard.updated_at,
        # The relationship is declared `order_by="DashboardWidget.position"`
        # (backend/models/dashboard.py), so this is already in display order.
        widgets=[_widget_out(widget) for widget in dashboard.widgets],
    )


def _renumber(widgets: list[DashboardWidget]) -> None:
    """Rewrite ``position`` on ``widgets`` (already in the desired order) to 0..n-1.

    Used after a removal (close the gap left behind) and after a reorder
    (apply the new order) so ``position`` is always a contiguous, 0-based
    sequence within a dashboard - never a value with gaps or duplicates.
    """
    for index, widget in enumerate(widgets):
        widget.position = index


class DashboardService:
    """Create, read, update, and delete dashboards and their widgets."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        max_dashboards: int = DEFAULT_MAX_DASHBOARDS,
        max_widgets_per_dashboard: int = DEFAULT_MAX_WIDGETS_PER_DASHBOARD,
    ) -> None:
        self._session_factory = session_factory
        self._max_dashboards = max_dashboards
        self._max_widgets_per_dashboard = max_widgets_per_dashboard

    # -- dashboards ---------------------------------------------------

    def create_dashboard(self, payload: DashboardCreate) -> DashboardSummary:
        """Create a new, empty dashboard.

        Raises ``BadRequestError`` once ``max_dashboards`` already exist.
        The count check and the insert happen inside the same transaction,
        so two requests racing to create the last allowed dashboard cannot
        both see the pre-insert count and both succeed: SQLite serializes
        writers at the database-file level, and the same count-then-insert
        pattern inside one transaction is the correct building block for a
        database (such as PostgreSQL) that instead uses row/table locking -
        see ``docs/dashboards.md`` for why a stronger guarantee (e.g. a
        dedicated counter row) is not needed at these limits.
        """
        with self._session_factory() as session, session.begin():
            count = session.execute(select(func.count()).select_from(Dashboard)).scalar_one()
            if count >= self._max_dashboards:
                raise BadRequestError(
                    f"The maximum of {self._max_dashboards} dashboards already exists."
                )
            dashboard = Dashboard(name=payload.name)
            session.add(dashboard)
            session.flush()
            return _dashboard_summary(dashboard)

    def list_dashboards(self) -> list[DashboardSummary]:
        with self._session_factory() as session:
            dashboards = session.execute(
                select(Dashboard).order_by(Dashboard.name, Dashboard.id)
            ).scalars()
            return [_dashboard_summary(dashboard) for dashboard in dashboards]

    def get_dashboard(self, dashboard_id: int) -> DashboardDetail:
        with self._session_factory() as session:
            dashboard = self._get_dashboard_or_404(session, dashboard_id)
            return _dashboard_detail(dashboard)

    def rename_dashboard(self, dashboard_id: int, payload: DashboardRename) -> DashboardSummary:
        with self._session_factory() as session, session.begin():
            dashboard = self._get_dashboard_or_404(session, dashboard_id)
            dashboard.name = payload.name
            session.flush()
            return _dashboard_summary(dashboard)

    def delete_dashboard(self, dashboard_id: int) -> None:
        """Delete a dashboard and every one of its widgets (cascades, see the model)."""
        with self._session_factory() as session, session.begin():
            dashboard = self._get_dashboard_or_404(session, dashboard_id)
            session.delete(dashboard)

    # -- widgets --------------------------------------------------------

    def add_widget(self, dashboard_id: int, payload: WidgetCreate) -> DashboardWidgetOut:
        """Append a new widget after the dashboard's existing widgets.

        Raises ``BadRequestError`` once the dashboard already has
        ``max_widgets_per_dashboard`` widgets.
        """
        with self._session_factory() as session, session.begin():
            dashboard = self._get_dashboard_or_404(session, dashboard_id)
            if len(dashboard.widgets) >= self._max_widgets_per_dashboard:
                raise BadRequestError(
                    f"This dashboard already has the maximum of "
                    f"{self._max_widgets_per_dashboard} widgets."
                )
            widget = DashboardWidget(
                position=len(dashboard.widgets),
                title=payload.title,
                question=payload.question,
            )
            dashboard.widgets.append(widget)
            session.flush()
            return _widget_out(widget)

    def update_widget(
        self, dashboard_id: int, widget_id: int, payload: WidgetUpdate
    ) -> DashboardWidgetOut:
        """Change a widget's title, question, and/or position.

        A position change reorders the widget among its dashboard's other
        widgets (every widget's ``position`` is renumbered to stay a
        contiguous 0-based sequence); a target position past the end is
        clamped to "last", matching how a drag-and-drop reorder would
        normally behave rather than rejecting an out-of-range value.
        """
        with self._session_factory() as session, session.begin():
            dashboard = self._get_dashboard_or_404(session, dashboard_id)
            widget = self._get_widget_or_404(dashboard, widget_id)

            if payload.title is not None:
                widget.title = payload.title
            if payload.question is not None:
                widget.question = payload.question
            if payload.position is not None:
                self._reorder(dashboard, widget, payload.position)

            session.flush()
            return _widget_out(widget)

    def remove_widget(self, dashboard_id: int, widget_id: int) -> None:
        """Remove a widget and close the position gap it leaves behind."""
        with self._session_factory() as session, session.begin():
            dashboard = self._get_dashboard_or_404(session, dashboard_id)
            widget = self._get_widget_or_404(dashboard, widget_id)
            dashboard.widgets.remove(widget)  # triggers delete-orphan
            _renumber(sorted(dashboard.widgets, key=lambda w: w.position))
            session.flush()

    # -- internals --------------------------------------------------------

    def _get_dashboard_or_404(self, session: Session, dashboard_id: int) -> Dashboard:
        dashboard = session.get(Dashboard, dashboard_id)
        if dashboard is None:
            raise NotFoundError(f"Dashboard {dashboard_id} does not exist.")
        return dashboard

    def _get_widget_or_404(self, dashboard: Dashboard, widget_id: int) -> DashboardWidget:
        # Scoped to this dashboard's own widgets, not a global widget lookup:
        # a widget id that belongs to a different dashboard must not be
        # editable/removable through this one (see the module docstring).
        for widget in dashboard.widgets:
            if widget.id == widget_id:
                return widget
        raise NotFoundError(f"Widget {widget_id} does not exist on dashboard {dashboard.id}.")

    def _reorder(self, dashboard: Dashboard, widget: DashboardWidget, target_position: int) -> None:
        ordered = sorted(dashboard.widgets, key=lambda w: w.position)
        ordered.remove(widget)
        clamped = max(0, min(target_position, len(ordered)))
        ordered.insert(clamped, widget)
        _renumber(ordered)
