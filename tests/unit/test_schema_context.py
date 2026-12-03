"""Unit tests for the prompt-context formatter."""

from backend.schemas.schema_info import (
    CheckConstraintInfo,
    ColumnInfo,
    DatabaseSchema,
    ForeignKeyInfo,
    RelationshipInfo,
    TableInfo,
)
from backend.services.schema_context import format_schema_for_prompt


def _schema() -> DatabaseSchema:
    customers = TableInfo(
        name="customers",
        description="A customer.",
        columns=[
            ColumnInfo(name="customer_id", type="INTEGER", nullable=False, primary_key=True),
            ColumnInfo(name="email", type="VARCHAR(120)", nullable=False, primary_key=False),
            ColumnInfo(
                name="segment",
                type="VARCHAR(20)",
                nullable=False,
                primary_key=False,
                description="Consumer, Corporate or Small Business",
            ),
        ],
        primary_key=["customer_id"],
        foreign_keys=[],
        unique_constraints=[["email"]],
        check_constraints=[
            CheckConstraintInfo(
                name="ck_segment", expression="segment IN ('Consumer', 'Corporate')"
            )
        ],
        indexes=[],
    )
    orders = TableInfo(
        name="orders",
        columns=[
            ColumnInfo(name="order_id", type="INTEGER", nullable=False, primary_key=True),
            ColumnInfo(name="customer_id", type="INTEGER", nullable=False, primary_key=False),
            ColumnInfo(name="note", type="TEXT", nullable=True, primary_key=False),
        ],
        primary_key=["order_id"],
        foreign_keys=[
            ForeignKeyInfo(
                columns=["customer_id"],
                referred_table="customers",
                referred_columns=["customer_id"],
            )
        ],
        unique_constraints=[["order_id", "customer_id"]],
        check_constraints=[],
        indexes=[],
    )
    return DatabaseSchema(
        dialect="sqlite",
        tables=[customers, orders],
        relationships=[
            RelationshipInfo(
                from_table="orders",
                from_columns=["customer_id"],
                to_table="customers",
                to_columns=["customer_id"],
            )
        ],
    )


def test_prompt_context_describes_tables_columns_and_keys() -> None:
    text = format_schema_for_prompt(_schema())

    assert "DATABASE DIALECT: sqlite" in text
    assert "TABLE customers -- A customer." in text
    assert "  customer_id INTEGER PRIMARY KEY" in text
    assert "  email VARCHAR(120) NOT NULL UNIQUE" in text
    assert "-- Consumer, Corporate or Small Business" in text
    assert "  customer_id INTEGER NOT NULL REFERENCES customers(customer_id)" in text
    assert "  note TEXT" in text
    assert "note TEXT NOT NULL" not in text


def test_prompt_context_lists_constraints_and_relationships() -> None:
    text = format_schema_for_prompt(_schema())

    assert "  CHECK segment IN ('Consumer', 'Corporate')" in text
    assert "  UNIQUE (order_id, customer_id)" in text
    assert "RELATIONSHIPS\n  orders.customer_id -> customers.customer_id" in text


def test_prompt_context_is_deterministic() -> None:
    assert format_schema_for_prompt(_schema()) == format_schema_for_prompt(_schema())
