"""Integration tests for schema discovery and table previews against real databases."""

import pytest
from sqlalchemy import Engine

from backend.core.exceptions import NotFoundError, ServiceUnavailableError
from backend.database.engine import create_db_engine
from backend.repositories.schema_repository import SchemaRepository
from backend.repositories.table_repository import TableRepository
from backend.schemas.schema_info import DatabaseSchema, TableInfo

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
}


@pytest.fixture
def schema(empty_engine: Engine) -> DatabaseSchema:
    return SchemaRepository(empty_engine).discover()


def _table(schema: DatabaseSchema, name: str) -> TableInfo:
    return next(table for table in schema.tables if table.name == name)


def test_discovers_every_business_table_and_skips_bookkeeping(schema: DatabaseSchema) -> None:
    assert {table.name for table in schema.tables} == EXPECTED_TABLES
    assert schema.dialect == "sqlite"


def test_schema_discovery_supports_custom_exclusions(empty_engine: Engine) -> None:
    schema = SchemaRepository(
        empty_engine,
        excluded_tables=frozenset({"customers"}),
    ).discover()

    table_names = {table.name for table in schema.tables}

    assert "customers" not in table_names
    assert "products" in table_names
    assert "dashboards" in table_names
    assert "dashboard_widgets" in table_names


def test_schema_discovery_can_disable_default_exclusions(
    empty_engine: Engine,
) -> None:
    schema = SchemaRepository(
        empty_engine,
        excluded_tables=frozenset(),
    ).discover()

    table_names = {table.name for table in schema.tables}

    assert {"alembic_version", "dashboards", "dashboard_widgets"}.issubset(
        table_names
    )


def test_discovers_primary_keys_and_column_details(schema: DatabaseSchema) -> None:
    sales = _table(schema, "sales")
    columns = {column.name: column for column in sales.columns}

    assert sales.primary_key == ["sale_id"]
    assert columns["sale_id"].primary_key
    assert not columns["revenue"].nullable
    assert columns["revenue"].type.startswith("NUMERIC")


def test_discovers_foreign_keys_and_relationships(schema: DatabaseSchema) -> None:
    sales = _table(schema, "sales")
    targets = {fk.referred_table: fk.referred_columns for fk in sales.foreign_keys}
    joins = {(r.from_table, r.to_table) for r in schema.relationships}

    assert targets == {"orders": ["order_id"], "products": ["product_id"]}
    assert ("sales", "orders") in joins
    assert ("employees", "employees") in joins
    assert len(schema.relationships) == 11


def test_discovers_unique_check_and_index_details(schema: DatabaseSchema) -> None:
    customers = _table(schema, "customers")
    inventory = _table(schema, "inventory")
    orders = _table(schema, "orders")

    assert ["email"] in customers.unique_constraints
    assert ["product_id", "region_id"] in inventory.unique_constraints
    assert any("'Consumer'" in check.expression for check in customers.check_constraints)
    assert "ix_orders_order_date" in {index.name for index in orders.indexes}


def test_business_definitions_come_from_the_models(schema: DatabaseSchema) -> None:
    sales = _table(schema, "sales")
    revenue = next(column for column in sales.columns if column.name == "revenue")

    assert sales.description is not None
    assert sales.description.startswith("An order line item")
    assert revenue.description is not None
    assert "Net revenue" in revenue.description


def test_sample_rows_are_ordered_by_primary_key_and_limited(seeded_engine: Engine) -> None:
    preview = TableRepository(seeded_engine).sample_rows("sales", 5)

    assert preview.table == "sales"
    assert [row["sale_id"] for row in preview.rows] == [1, 2, 3, 4, 5]
    assert "revenue" in preview.columns
    assert preview.limit == 5


def test_sample_rows_reject_unknown_tables(seeded_engine: Engine) -> None:
    with pytest.raises(NotFoundError):
        TableRepository(seeded_engine).sample_rows("sqlite_master", 5)


def test_unreadable_database_raises_service_unavailable() -> None:
    engine = create_db_engine("sqlite:////no-such-directory/app.db")

    with pytest.raises(ServiceUnavailableError):
        SchemaRepository(engine).discover()
    with pytest.raises(ServiceUnavailableError):
        TableRepository(engine).sample_rows("sales", 5)
    engine.dispose()


def test_sample_rows_support_tables_not_defined_in_orm(empty_engine: Engine) -> None:
    """Uploaded databases can contain tables absent from application ORM models."""
    with empty_engine.begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TABLE uploaded_metrics (
                metric_id INTEGER PRIMARY KEY,
                metric_name TEXT NOT NULL,
                metric_value REAL
            )
            """
        )
        connection.exec_driver_sql(
            """
            INSERT INTO uploaded_metrics (metric_id, metric_name, metric_value)
            VALUES (1, 'Revenue', 12500.50)
            """
        )

    preview = TableRepository(empty_engine).sample_rows("uploaded_metrics", 5)

    assert preview.table == "uploaded_metrics"
    assert preview.columns == ["metric_id", "metric_name", "metric_value"]
    assert len(preview.rows) == 1
    assert preview.rows[0]["metric_name"] == "Revenue"
    assert preview.rows[0]["metric_value"] == 12500.50

def test_sample_rows_support_tables_without_primary_keys(
    empty_engine: Engine,
) -> None:
    with empty_engine.begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TABLE metrics (
                metric_name TEXT NOT NULL,
                metric_value REAL
            )
            """
        )
        connection.exec_driver_sql(
            """
            INSERT INTO metrics (metric_name, metric_value)
            VALUES ('Revenue', 12500.50)
            """
        )

    preview = TableRepository(empty_engine).sample_rows("metrics", 5)

    assert preview.table == "metrics"
    assert preview.columns == ["metric_name", "metric_value"]
    assert len(preview.rows) == 1
    assert preview.rows[0]["metric_name"] == "Revenue"