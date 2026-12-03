"""Unit tests for the dashboard ORM models (Phase 11, Step 11A).

These exercise the ``Dashboard``/``DashboardWidget`` models directly through
the ORM, against a freshly migrated database — distinct from
``tests/integration/test_migrations.py``, which checks the migration's raw
DDL (tables, indexes, FK cascade at the SQL level) rather than ORM behavior
(relationship loading order, ``delete-orphan`` cascade through a session).
"""

from sqlalchemy import Engine

from backend.database.engine import create_session_factory
from backend.models import Dashboard, DashboardWidget


def test_a_dashboard_round_trips_with_its_widgets_in_position_order(empty_engine: Engine) -> None:
    session_factory = create_session_factory(empty_engine)

    with session_factory() as session:
        dashboard = Dashboard(name="Sales overview")
        dashboard.widgets.append(
            DashboardWidget(position=1, title="Revenue trend", question="Revenue by month")
        )
        dashboard.widgets.append(
            DashboardWidget(position=0, title="Total revenue", question="Total revenue")
        )
        session.add(dashboard)
        session.commit()
        dashboard_id = dashboard.id

    with session_factory() as session:
        loaded = session.get(Dashboard, dashboard_id)

        assert loaded is not None
        assert loaded.name == "Sales overview"
        assert loaded.created_at is not None
        assert loaded.updated_at is not None
        # The relationship is declared ``order_by="DashboardWidget.position"``,
        # so widgets load in position order regardless of insertion order.
        assert [w.title for w in loaded.widgets] == ["Total revenue", "Revenue trend"]
        assert all(w.dashboard_id == dashboard_id for w in loaded.widgets)


def test_deleting_a_dashboard_deletes_its_widgets_via_the_orm(empty_engine: Engine) -> None:
    """``cascade="all, delete-orphan"`` removes widgets when the ORM deletes their dashboard."""
    session_factory = create_session_factory(empty_engine)

    with session_factory() as session:
        dashboard = Dashboard(name="Temp")
        dashboard.widgets.append(DashboardWidget(position=0, title="KPI", question="Total revenue"))
        session.add(dashboard)
        session.commit()
        dashboard_id = dashboard.id

    with session_factory() as session:
        session.delete(session.get(Dashboard, dashboard_id))
        session.commit()

    with session_factory() as session:
        assert session.get(Dashboard, dashboard_id) is None
        assert session.query(DashboardWidget).filter_by(dashboard_id=dashboard_id).count() == 0


def test_removing_a_widget_from_the_collection_deletes_the_orphan(empty_engine: Engine) -> None:
    """``delete-orphan`` removes a widget that is taken out of ``dashboard.widgets``."""
    session_factory = create_session_factory(empty_engine)

    with session_factory() as session:
        dashboard = Dashboard(name="Temp")
        dashboard.widgets.append(DashboardWidget(position=0, title="KPI", question="Total revenue"))
        session.add(dashboard)
        session.commit()
        dashboard_id = dashboard.id

    with session_factory() as session:
        loaded = session.get(Dashboard, dashboard_id)
        assert loaded is not None
        loaded.widgets.clear()
        session.commit()

    with session_factory() as session:
        assert session.query(DashboardWidget).filter_by(dashboard_id=dashboard_id).count() == 0
        # The dashboard itself is untouched.
        assert session.get(Dashboard, dashboard_id) is not None
