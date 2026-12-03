"""Integration tests: the database itself must reject invalid data."""

from datetime import date
from typing import Any

import pytest
from sqlalchemy import Engine, insert
from sqlalchemy.exc import IntegrityError

from backend.models import Base

# One valid row per table. Ids 1 are inserted as parents; tests insert id 2 variants.
VALID: dict[str, dict[str, Any]] = {
    "regions": {"region_id": 1, "name": "West", "country": "United States"},
    "categories": {"category_id": 1, "name": "Electronics", "description": "Gadgets"},
    "employees": {
        "employee_id": 1,
        "first_name": "Ana",
        "last_name": "Lee",
        "email": "ana.lee1@retailco.example",
        "role": "Sales Representative",
        "region_id": 1,
        "manager_id": None,
        "hire_date": date(2020, 1, 1),
    },
    "customers": {
        "customer_id": 1,
        "first_name": "Sam",
        "last_name": "Kim",
        "email": "sam.kim1@example.com",
        "segment": "Consumer",
        "region_id": 1,
        "city": "Seattle",
        "state": "Washington",
        "signup_date": date(2024, 5, 1),
    },
    "products": {
        "product_id": 1,
        "sku": "ELE-001",
        "name": "Phone",
        "category_id": 1,
        "sub_category": "Phones",
        "unit_price": 100.0,
        "unit_cost": 70.0,
        "is_active": True,
    },
    "orders": {
        "order_id": 1,
        "customer_id": 1,
        "employee_id": 1,
        "order_date": date(2025, 3, 10),
        "ship_date": date(2025, 3, 12),
        "ship_mode": "Standard",
    },
    "sales": {
        "sale_id": 1,
        "order_id": 1,
        "product_id": 1,
        "quantity": 2,
        "unit_price": 100.0,
        "discount": 0.1,
        "revenue": 180.0,
        "cost": 140.0,
        "profit": 40.0,
    },
    "returns": {
        "return_id": 1,
        "sale_id": 1,
        "return_date": date(2025, 3, 20),
        "quantity": 1,
        "reason": "Defective",
        "refund_amount": 90.0,
    },
    "inventory": {
        "inventory_id": 1,
        "product_id": 1,
        "region_id": 1,
        "quantity_on_hand": 10,
        "reorder_level": 5,
        "last_restocked_date": date(2026, 8, 1),
    },
}

# A second row must change these columns to stay unique. Inventory reuses product 1,
# so it moves to the extra region created by the ``parents`` fixture.
UNIQUE_REFRESH: dict[str, dict[str, Any]] = {
    "regions": {"name": "East"},
    "categories": {"name": "Furniture"},
    "employees": {"email": "ana.lee2@retailco.example"},
    "customers": {"email": "sam.kim2@example.com"},
    "products": {"sku": "ELE-002"},
    "inventory": {"region_id": 3},
}

PRIMARY_KEYS = {
    "regions": "region_id",
    "categories": "category_id",
    "employees": "employee_id",
    "customers": "customer_id",
    "products": "product_id",
    "orders": "order_id",
    "sales": "sale_id",
    "returns": "return_id",
    "inventory": "inventory_id",
}


def _second_row(table: str, **overrides: Any) -> dict[str, Any]:
    """A valid second row for ``table``, with ``overrides`` applied on top."""
    row = {**VALID[table], PRIMARY_KEYS[table]: 2, **UNIQUE_REFRESH.get(table, {})}
    row.update(overrides)
    return row


@pytest.fixture
def parents(empty_engine: Engine) -> Engine:
    """The empty database with one valid row in every table, plus a spare region (id 3)."""
    tables = Base.metadata.tables
    with empty_engine.begin() as connection:
        for name, row in VALID.items():
            connection.execute(insert(tables[name]), row)
        connection.execute(
            insert(tables["regions"]),
            {"region_id": 3, "name": "South", "country": "United States"},
        )
    return empty_engine


def _insert(engine: Engine, table: str, row: dict[str, Any]) -> None:
    with engine.begin() as connection:
        connection.execute(insert(Base.metadata.tables[table]), row)


@pytest.mark.parametrize("table", list(VALID))
def test_a_valid_second_row_is_accepted(parents: Engine, table: str) -> None:
    """Control: proves the invalid cases below fail because of their override only."""
    _insert(parents, table, _second_row(table))


INVALID_CASES: list[tuple[str, dict[str, Any]]] = [
    # foreign keys
    ("orders", {"customer_id": 999}),
    ("orders", {"employee_id": 999}),
    ("sales", {"product_id": 999}),
    ("sales", {"order_id": 999}),
    ("returns", {"sale_id": 999}),
    ("customers", {"region_id": 999}),
    ("employees", {"manager_id": 999}),
    ("products", {"category_id": 999}),
    ("inventory", {"product_id": 999}),
    # unique constraints
    ("customers", {"email": "sam.kim1@example.com"}),
    ("employees", {"email": "ana.lee1@retailco.example"}),
    ("products", {"sku": "ELE-001"}),
    ("regions", {"name": "West"}),
    ("categories", {"name": "Electronics"}),
    ("inventory", {"region_id": 1}),
    # check constraints
    ("customers", {"segment": "VIP"}),
    ("employees", {"role": "CEO"}),
    ("products", {"unit_price": 0}),
    ("products", {"unit_cost": 0}),
    ("orders", {"ship_mode": "Teleport"}),
    ("orders", {"ship_date": date(2025, 3, 1)}),
    ("sales", {"quantity": 0}),
    ("sales", {"unit_price": 0}),
    ("sales", {"discount": 0.9}),
    ("sales", {"discount": -0.1}),
    ("sales", {"revenue": -1}),
    ("sales", {"cost": -1}),
    ("returns", {"reason": "Bored"}),
    ("returns", {"quantity": 0}),
    ("returns", {"refund_amount": -5}),
    ("inventory", {"quantity_on_hand": -1}),
    ("inventory", {"reorder_level": -1}),
]


@pytest.mark.parametrize(("table", "overrides"), INVALID_CASES)
def test_database_rejects_invalid_rows(
    parents: Engine, table: str, overrides: dict[str, Any]
) -> None:
    with pytest.raises(IntegrityError):
        _insert(parents, table, _second_row(table, **overrides))
