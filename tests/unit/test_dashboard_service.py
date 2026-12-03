"""Unit tests for ``DashboardService`` (Phase 11, Step 11B).

Every test works through ``DashboardService`` only - no table is read or
written directly - against a freshly migrated, isolated SQLite database
(the existing ``empty_engine`` fixture, ``tests/conftest.py``), mirroring the
project's existing integration-test conventions for anything that touches a
real database.
"""

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.sql import FromClause

from backend.core.exceptions import BadRequestError, NotFoundError
from backend.dashboards.service import (
    DEFAULT_MAX_DASHBOARDS,
    DEFAULT_MAX_WIDGETS_PER_DASHBOARD,
    DashboardService,
)
from backend.database.engine import create_session_factory
from backend.models.dashboard import Dashboard, DashboardWidget
from backend.schemas.dashboard import DashboardCreate, DashboardRename, WidgetCreate, WidgetUpdate


@pytest.fixture
def service(empty_engine: Engine) -> DashboardService:
    return DashboardService(create_session_factory(empty_engine))


def _row_count(engine: Engine, table: FromClause) -> int:
    with engine.connect() as connection:
        return connection.execute(select(func.count()).select_from(table)).scalar_one()


# -- dashboards -------------------------------------------------------------


def test_create_dashboard_returns_a_summary_with_zero_widgets(service: DashboardService) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Sales overview"))

    assert summary.id is not None
    assert summary.name == "Sales overview"
    assert summary.widget_count == 0
    assert summary.created_at is not None
    assert summary.updated_at is not None


def test_list_dashboards_returns_every_created_dashboard(service: DashboardService) -> None:
    service.create_dashboard(DashboardCreate(name="B dashboard"))
    service.create_dashboard(DashboardCreate(name="A dashboard"))

    names = [d.name for d in service.list_dashboards()]

    assert names == ["A dashboard", "B dashboard"]  # ordered by name


def test_list_dashboards_is_empty_initially(service: DashboardService) -> None:
    assert service.list_dashboards() == []


def test_get_dashboard_returns_its_widgets_in_position_order(service: DashboardService) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Sales overview"))
    service.add_widget(summary.id, WidgetCreate(title="Revenue", question="Total revenue"))
    service.add_widget(summary.id, WidgetCreate(title="Trend", question="Revenue by month"))

    detail = service.get_dashboard(summary.id)

    assert detail.name == "Sales overview"
    assert [w.title for w in detail.widgets] == ["Revenue", "Trend"]
    assert [w.position for w in detail.widgets] == [0, 1]


def test_get_unknown_dashboard_raises_not_found(service: DashboardService) -> None:
    with pytest.raises(NotFoundError):
        service.get_dashboard(999)


def test_rename_dashboard_changes_its_name_and_bumps_updated_at(
    service: DashboardService,
) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Old name"))

    renamed = service.rename_dashboard(summary.id, DashboardRename(name="New name"))

    assert renamed.name == "New name"
    assert renamed.updated_at >= summary.updated_at


def test_rename_unknown_dashboard_raises_not_found(service: DashboardService) -> None:
    with pytest.raises(NotFoundError):
        service.rename_dashboard(999, DashboardRename(name="New name"))


def test_delete_dashboard_removes_it(service: DashboardService, empty_engine: Engine) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Temp"))

    service.delete_dashboard(summary.id)

    with pytest.raises(NotFoundError):
        service.get_dashboard(summary.id)
    assert _row_count(empty_engine, Dashboard.__table__) == 0


def test_delete_dashboard_deletes_its_widgets(
    service: DashboardService, empty_engine: Engine
) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Temp"))
    service.add_widget(summary.id, WidgetCreate(title="KPI", question="Total revenue"))

    service.delete_dashboard(summary.id)

    assert _row_count(empty_engine, DashboardWidget.__table__) == 0


def test_delete_unknown_dashboard_raises_not_found(service: DashboardService) -> None:
    with pytest.raises(NotFoundError):
        service.delete_dashboard(999)


def test_dashboard_limit_allows_exactly_the_configured_maximum(
    service: DashboardService,
) -> None:
    assert DEFAULT_MAX_DASHBOARDS == 50  # pins the documented default

    for i in range(DEFAULT_MAX_DASHBOARDS):
        service.create_dashboard(DashboardCreate(name=f"Dashboard {i}"))

    assert len(service.list_dashboards()) == DEFAULT_MAX_DASHBOARDS


def test_dashboard_limit_rejects_the_one_past_the_maximum(
    service: DashboardService, empty_engine: Engine
) -> None:
    for i in range(DEFAULT_MAX_DASHBOARDS):
        service.create_dashboard(DashboardCreate(name=f"Dashboard {i}"))

    with pytest.raises(BadRequestError):
        service.create_dashboard(DashboardCreate(name="One too many"))

    # The rejected attempt left no partial row behind (transaction rollback).
    assert _row_count(empty_engine, Dashboard.__table__) == DEFAULT_MAX_DASHBOARDS


# -- widgets ------------------------------------------------------------


def test_add_widget_appends_after_existing_widgets(service: DashboardService) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Dashboard"))
    first = service.add_widget(summary.id, WidgetCreate(title="A", question="Q A"))
    second = service.add_widget(summary.id, WidgetCreate(title="B", question="Q B"))

    assert first.position == 0
    assert second.position == 1


def test_add_widget_to_unknown_dashboard_raises_not_found(service: DashboardService) -> None:
    with pytest.raises(NotFoundError):
        service.add_widget(999, WidgetCreate(title="A", question="Q A"))


def test_update_widget_title_and_question(service: DashboardService) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Dashboard"))
    widget = service.add_widget(summary.id, WidgetCreate(title="Old", question="Old question"))

    updated = service.update_widget(
        summary.id, widget.id, WidgetUpdate(title="New", question="New question")
    )

    assert updated.title == "New"
    assert updated.question == "New question"
    assert updated.position == widget.position  # unchanged: no position given


def test_update_widget_can_change_only_the_title(service: DashboardService) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Dashboard"))
    widget = service.add_widget(summary.id, WidgetCreate(title="Old", question="Same question"))

    updated = service.update_widget(summary.id, widget.id, WidgetUpdate(title="New"))

    assert updated.title == "New"
    assert updated.question == "Same question"


def test_update_unknown_widget_raises_not_found(service: DashboardService) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Dashboard"))

    with pytest.raises(NotFoundError):
        service.update_widget(summary.id, 999, WidgetUpdate(title="New"))


def test_update_widget_belonging_to_a_different_dashboard_raises_not_found(
    service: DashboardService,
) -> None:
    """Ownership check: a real widget id is not editable through the wrong dashboard."""
    dashboard_a = service.create_dashboard(DashboardCreate(name="A"))
    dashboard_b = service.create_dashboard(DashboardCreate(name="B"))
    widget = service.add_widget(dashboard_a.id, WidgetCreate(title="A widget", question="Q"))

    with pytest.raises(NotFoundError):
        service.update_widget(dashboard_b.id, widget.id, WidgetUpdate(title="Hijacked"))


def test_remove_widget_from_a_different_dashboard_raises_not_found(
    service: DashboardService,
) -> None:
    dashboard_a = service.create_dashboard(DashboardCreate(name="A"))
    dashboard_b = service.create_dashboard(DashboardCreate(name="B"))
    widget = service.add_widget(dashboard_a.id, WidgetCreate(title="A widget", question="Q"))

    with pytest.raises(NotFoundError):
        service.remove_widget(dashboard_b.id, widget.id)
    # The widget was never touched.
    assert service.get_dashboard(dashboard_a.id).widgets[0].id == widget.id


def test_remove_widget_renumbers_the_remaining_widgets_contiguously(
    service: DashboardService,
) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Dashboard"))
    first = service.add_widget(summary.id, WidgetCreate(title="A", question="Q A"))
    middle = service.add_widget(summary.id, WidgetCreate(title="B", question="Q B"))
    last = service.add_widget(summary.id, WidgetCreate(title="C", question="Q C"))

    service.remove_widget(summary.id, middle.id)

    remaining = service.get_dashboard(summary.id).widgets
    assert [w.id for w in remaining] == [first.id, last.id]
    assert [w.position for w in remaining] == [0, 1]


def test_remove_unknown_widget_raises_not_found(service: DashboardService) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Dashboard"))

    with pytest.raises(NotFoundError):
        service.remove_widget(summary.id, 999)


def test_update_widget_position_moves_it_and_renumbers_the_others(
    service: DashboardService,
) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Dashboard"))
    a = service.add_widget(summary.id, WidgetCreate(title="A", question="Q A"))
    b = service.add_widget(summary.id, WidgetCreate(title="B", question="Q B"))
    c = service.add_widget(summary.id, WidgetCreate(title="C", question="Q C"))

    service.update_widget(summary.id, c.id, WidgetUpdate(position=0))

    reordered = service.get_dashboard(summary.id).widgets
    assert [w.id for w in reordered] == [c.id, a.id, b.id]
    assert [w.position for w in reordered] == [0, 1, 2]


def test_update_widget_position_past_the_end_is_clamped_to_last(
    service: DashboardService,
) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Dashboard"))
    a = service.add_widget(summary.id, WidgetCreate(title="A", question="Q A"))
    b = service.add_widget(summary.id, WidgetCreate(title="B", question="Q B"))

    service.update_widget(summary.id, a.id, WidgetUpdate(position=99))

    reordered = service.get_dashboard(summary.id).widgets
    assert [w.id for w in reordered] == [b.id, a.id]
    assert [w.position for w in reordered] == [0, 1]


def test_widget_limit_allows_exactly_the_configured_maximum(service: DashboardService) -> None:
    assert DEFAULT_MAX_WIDGETS_PER_DASHBOARD == 20  # pins the documented default
    summary = service.create_dashboard(DashboardCreate(name="Dashboard"))

    for i in range(DEFAULT_MAX_WIDGETS_PER_DASHBOARD):
        service.add_widget(summary.id, WidgetCreate(title=f"W{i}", question=f"Q{i}"))

    assert len(service.get_dashboard(summary.id).widgets) == DEFAULT_MAX_WIDGETS_PER_DASHBOARD


def test_widget_limit_rejects_the_one_past_the_maximum(
    service: DashboardService, empty_engine: Engine
) -> None:
    summary = service.create_dashboard(DashboardCreate(name="Dashboard"))
    for i in range(DEFAULT_MAX_WIDGETS_PER_DASHBOARD):
        service.add_widget(summary.id, WidgetCreate(title=f"W{i}", question=f"Q{i}"))

    with pytest.raises(BadRequestError):
        service.add_widget(summary.id, WidgetCreate(title="One too many", question="Q"))

    # The rejected attempt left no partial row behind (transaction rollback).
    assert _row_count(empty_engine, DashboardWidget.__table__) == DEFAULT_MAX_WIDGETS_PER_DASHBOARD


def test_widget_limit_is_per_dashboard_not_global(service: DashboardService) -> None:
    """A full dashboard does not block widgets on a different one."""
    full = service.create_dashboard(DashboardCreate(name="Full"))
    other = service.create_dashboard(DashboardCreate(name="Other"))
    for i in range(DEFAULT_MAX_WIDGETS_PER_DASHBOARD):
        service.add_widget(full.id, WidgetCreate(title=f"W{i}", question=f"Q{i}"))

    widget = service.add_widget(other.id, WidgetCreate(title="OK", question="Q"))

    assert widget.position == 0
