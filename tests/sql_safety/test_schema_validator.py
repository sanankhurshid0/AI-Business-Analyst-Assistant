"""Unit and integration tests for schema validation (Phase 8, Checkpoint 8B)."""

import pytest
from sqlalchemy import Engine

from backend.repositories.schema_repository import SchemaRepository
from backend.schemas.schema_info import ColumnInfo, DatabaseSchema, TableInfo
from backend.sql_safety.ast_validator import parse_single_select
from backend.sql_safety.errors import SqlUnknownColumnError, SqlUnknownTableError
from backend.sql_safety.schema_validator import validate_schema

DIALECT = "sqlite"


def _column(name: str, type_: str = "INTEGER") -> ColumnInfo:
    return ColumnInfo(name=name, type=type_, nullable=True, primary_key=False)


@pytest.fixture
def schema() -> DatabaseSchema:
    """A small synthetic schema, independent of the real seeded database."""
    sales = TableInfo(
        name="sales",
        columns=[
            _column("id"),
            _column("revenue", "FLOAT"),
            _column("category_id"),
            _column("customer_id"),
        ],
        primary_key=["id"],
        foreign_keys=[],
        unique_constraints=[],
        check_constraints=[],
        indexes=[],
    )
    orders = TableInfo(
        name="orders",
        columns=[_column("id"), _column("customer_id")],
        primary_key=["id"],
        foreign_keys=[],
        unique_constraints=[],
        check_constraints=[],
        indexes=[],
    )
    return DatabaseSchema(dialect=DIALECT, tables=[sales, orders], relationships=[])


def _validate(sql: str, schema: DatabaseSchema) -> None:
    statement = parse_single_select(sql, dialect=DIALECT)
    validate_schema(statement, schema=schema, dialect=DIALECT)


# -- Accepted -------------------------------------------------------------------


def test_known_table_and_columns_are_accepted(schema: DatabaseSchema) -> None:
    _validate("SELECT id, revenue FROM sales", schema)


def test_select_star_is_accepted(schema: DatabaseSchema) -> None:
    _validate("SELECT * FROM sales", schema)


def test_a_join_on_real_columns_is_accepted(schema: DatabaseSchema) -> None:
    _validate(
        "SELECT sales.id FROM sales JOIN orders ON sales.customer_id = orders.customer_id",
        schema,
    )


def test_an_aggregation_over_real_columns_is_accepted(schema: DatabaseSchema) -> None:
    _validate("SELECT category_id, SUM(revenue) FROM sales GROUP BY category_id", schema)


def test_a_cte_referencing_real_columns_is_accepted(schema: DatabaseSchema) -> None:
    _validate("WITH t AS (SELECT id, revenue FROM sales) SELECT id, revenue FROM t", schema)


# -- Rejected: unknown table ------------------------------------------------------


def test_an_unknown_table_is_rejected(schema: DatabaseSchema) -> None:
    with pytest.raises(SqlUnknownTableError):
        _validate("SELECT * FROM nonexistent_table", schema)


def test_an_unknown_table_in_a_join_is_rejected(schema: DatabaseSchema) -> None:
    with pytest.raises(SqlUnknownTableError):
        _validate(
            "SELECT sales.id FROM sales JOIN missing_table ON sales.id = missing_table.id",
            schema,
        )


# -- Rejected: unknown or ambiguous column ----------------------------------------


def test_an_unknown_column_is_rejected(schema: DatabaseSchema) -> None:
    with pytest.raises(SqlUnknownColumnError):
        _validate("SELECT nonexistent_column FROM sales", schema)


def test_an_unknown_column_in_a_where_clause_is_rejected(schema: DatabaseSchema) -> None:
    with pytest.raises(SqlUnknownColumnError):
        _validate("SELECT * FROM sales WHERE nonexistent_column = 1", schema)


def test_an_unknown_column_inside_a_cte_is_rejected(schema: DatabaseSchema) -> None:
    with pytest.raises(SqlUnknownColumnError):
        _validate("WITH t AS (SELECT nonexistent_column FROM sales) SELECT * FROM t", schema)


def test_an_ambiguous_column_between_joined_tables_is_rejected(schema: DatabaseSchema) -> None:
    with pytest.raises(SqlUnknownColumnError):
        _validate(
            "SELECT customer_id FROM sales JOIN orders ON sales.customer_id = orders.customer_id",
            schema,
        )


# -- Integration: the real, discovered database schema ---------------------------


def test_against_the_real_schema_a_valid_cross_table_query_is_accepted(
    empty_engine: Engine,
) -> None:
    real_schema = SchemaRepository(empty_engine).discover()
    _validate(
        "SELECT s.sale_id, s.revenue, o.order_date "
        "FROM sales s JOIN orders o ON s.order_id = o.order_id",
        real_schema,
    )


def test_against_the_real_schema_an_unknown_column_is_rejected(empty_engine: Engine) -> None:
    real_schema = SchemaRepository(empty_engine).discover()
    with pytest.raises(SqlUnknownColumnError):
        _validate("SELECT store_name FROM sales", real_schema)
