"""Request/response schemas for saved dashboards (Phase 11B).

Mirrors ``backend.models.dashboard``: a dashboard is a named, ordered list of
saved questions. These schemas carry no computed analysis, chart, or query
result — only the dashboard's own metadata and its widgets' saved
``question`` text (see ``backend/dashboards/service.py`` and
``docs/dashboards.md``).

Every required string here is stripped and rejected if empty or
whitespace-only (``str_strip_whitespace`` below), and every length limit is
enforced by rejecting input that exceeds it — never by silently truncating
it. The 50-dashboard / 20-widget-per-dashboard limits are *not* expressible
as a field constraint (they depend on how many rows already exist), so they
are enforced by ``backend.dashboards.service.DashboardService`` instead, via
the same ``BadRequestError`` the rest of the API already uses for a rejected,
well-formed request.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

NAME_MAX_LENGTH = 120
TITLE_MAX_LENGTH = 120
QUESTION_MAX_LENGTH = 500


class DashboardCreate(BaseModel):
    """Create a new, empty dashboard."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)


class DashboardRename(BaseModel):
    """Rename an existing dashboard."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)


class WidgetCreate(BaseModel):
    """Add a new saved question to a dashboard.

    ``position`` is not settable here: a new widget is always appended after
    the dashboard's existing widgets (see
    ``DashboardService.add_widget``) — a caller who wants a specific order
    reorders afterward via ``WidgetUpdate.position``.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=TITLE_MAX_LENGTH)
    question: str = Field(min_length=1, max_length=QUESTION_MAX_LENGTH)


class WidgetUpdate(BaseModel):
    """Change a widget's title, question, and/or position.

    Every field is optional so a caller can change just one thing, but at
    least one must be given — an update with nothing to change is a caller
    bug, not a silent no-op. A field that *is* given still can't be empty or
    whitespace-only: ``None`` means "leave this field alone", not "clear it".
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=TITLE_MAX_LENGTH)
    question: str | None = Field(default=None, min_length=1, max_length=QUESTION_MAX_LENGTH)
    position: int | None = Field(
        default=None, ge=0, description="0-based target position among the dashboard's widgets."
    )

    @model_validator(mode="after")
    def _at_least_one_field(self) -> "WidgetUpdate":
        if self.title is None and self.question is None and self.position is None:
            raise ValueError("At least one of title, question, or position must be given.")
        return self


class DashboardWidgetOut(BaseModel):
    """One widget, as returned in a dashboard's detail view."""

    id: int
    position: int = Field(ge=0)
    title: str
    question: str
    created_at: datetime


class DashboardSummary(BaseModel):
    """One dashboard, as listed on the dashboard list page — no widget detail."""

    id: int
    name: str
    widget_count: int = Field(ge=0)
    created_at: datetime
    updated_at: datetime


class DashboardDetail(BaseModel):
    """One dashboard with its widgets, in display order.

    ``widgets`` carries only each saved ``question`` and its display
    metadata — opening a dashboard means re-running every widget's question
    through ``POST /api/v1/analysis/execute`` (Phase 11F, frontend), not
    reading a stored result from here.
    """

    id: int
    name: str
    created_at: datetime
    updated_at: datetime
    widgets: list[DashboardWidgetOut] = Field(default_factory=list)
