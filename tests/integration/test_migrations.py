"""Integration tests for the Alembic migrations."""

from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, text

from backend.database.engine import create_db_engine
from backend.database.migrate import downgrade_to_base, upgrade_to_head
from backend.models import Base
from tests.helpers import sqlite_url

EXPECTED_TABLES = {
    "regions",
    "categories",
    "employees",
    "customers",
    "products",
    "orders",
    "sales",
    "returns",
    "inventory",
    "dashboards",
    "dashboard_widgets",
}

EXPECTED_INDEXES = {
    "customers": {"ix_customers_region_id"},
    "employees": {"ix_employees_region_id", "ix_employees_manager_id"},
    "products": {"ix_products_category_id"},
    "orders": {"ix_orders_customer_id", "ix_orders_employee_id", "ix_orders_order_date"},
    "sales": {"ix_sales_order_id", "ix_sales_product_id"},
    "returns": {"ix_returns_sale_id"},
    "inventory": {"ix_inventory_region_id"},
    "dashboard_widgets": {"ix_dashboard_widgets_dashboard_id"},
}


def test_upgrade_creates_every_table(empty_engine: Engine) -> None:
    tables = set(inspect(empty_engine).get_table_names())

    assert tables == EXPECTED_TABLES | {"alembic_version"}


def test_models_and_migrations_describe_the_same_schema(empty_engine: Engine) -> None:
    with empty_engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        differences = compare_metadata(context, Base.metadata)

    assert differences == []


@pytest.mark.parametrize("table", sorted(EXPECTED_INDEXES))
def test_foreign_key_and_filter_columns_are_indexed(empty_engine: Engine, table: str) -> None:
    index_names = {index["name"] for index in inspect(empty_engine).get_indexes(table)}

    assert EXPECTED_INDEXES[table] <= index_names


def test_relationships_are_declared_as_foreign_keys(empty_engine: Engine) -> None:
    inspector = inspect(empty_engine)

    def targets(table: str) -> set[str]:
        return {fk["referred_table"] for fk in inspector.get_foreign_keys(table)}

    assert targets("sales") == {"orders", "products"}
    assert targets("orders") == {"customers", "employees"}
    assert targets("returns") == {"sales"}
    assert targets("inventory") == {"products", "regions"}
    assert targets("dashboard_widgets") == {"dashboards"}


def test_dashboard_widget_is_dropped_when_its_dashboard_is_deleted(empty_engine: Engine) -> None:
    """``ondelete="CASCADE"`` on ``dashboard_widgets.dashboard_id`` is enforced by the DB itself."""
    with empty_engine.connect() as connection:
        connection.execute(text("INSERT INTO dashboards (id, name) VALUES (1, 'Sales overview')"))
        connection.execute(
            text(
                "INSERT INTO dashboard_widgets (id, dashboard_id, position, title, question) "
                "VALUES (1, 1, 0, 'Revenue', 'Total revenue this month')"
            )
        )
        connection.commit()

        connection.execute(text("DELETE FROM dashboards WHERE id = 1"))
        connection.commit()

        remaining = connection.execute(text("SELECT COUNT(*) FROM dashboard_widgets")).scalar_one()

    assert remaining == 0


def test_downgrade_removes_every_table(tmp_path: Path) -> None:
    url = sqlite_url(tmp_path / "downgrade.db")
    upgrade_to_head(url)

    downgrade_to_base(url)

    engine = create_db_engine(url)
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    engine.dispose()


def test_upgrade_is_idempotent(tmp_path: Path) -> None:
    url = sqlite_url(tmp_path / "twice.db")

    upgrade_to_head(url)
    upgrade_to_head(url)

    engine = create_db_engine(url)
    assert set(inspect(engine).get_table_names()) == EXPECTED_TABLES | {"alembic_version"}
    engine.dispose()
