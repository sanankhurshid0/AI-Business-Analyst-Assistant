"""Unit tests for the deterministic dataset generator (no database involved)."""

from datetime import date
from typing import Any

from backend.database.seeding import SeedConfig, SeedDataset, generate_dataset

Row = dict[str, Any]


def _index(rows: list[Row], key: str) -> dict[Any, Row]:
    return {row[key]: row for row in rows}


def test_generation_is_deterministic() -> None:
    config = SeedConfig(customer_count=120)

    assert generate_dataset(config).tables() == generate_dataset(config).tables()


def test_different_seeds_produce_different_data() -> None:
    first = generate_dataset(SeedConfig(seed=1, customer_count=120))
    second = generate_dataset(SeedConfig(seed=2, customer_count=120))

    assert first.orders != second.orders


def test_default_dataset_has_realistic_size(dataset: SeedDataset) -> None:
    counts = dataset.counts()

    assert counts["regions"] == 4
    assert counts["categories"] == 6
    assert counts["products"] == 60
    assert counts["customers"] == 1800
    assert counts["employees"] == 4 * (1 + 5)
    assert counts["inventory"] == counts["products"] * counts["regions"]
    assert 8_000 <= counts["orders"] <= 20_000
    assert counts["orders"] < counts["sales"] <= 6 * counts["orders"]
    assert 0 < counts["returns"] < counts["sales"]


def test_primary_keys_are_unique_and_sequential(dataset: SeedDataset) -> None:
    keys = {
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
    for table, rows in dataset.tables():
        assert [row[keys[table]] for row in rows] == list(range(1, len(rows) + 1)), table


def test_foreign_keys_resolve_inside_the_dataset(dataset: SeedDataset) -> None:
    region_ids = {row["region_id"] for row in dataset.regions}
    category_ids = {row["category_id"] for row in dataset.categories}
    employee_ids = {row["employee_id"] for row in dataset.employees}
    customer_ids = {row["customer_id"] for row in dataset.customers}
    product_ids = {row["product_id"] for row in dataset.products}
    order_ids = {row["order_id"] for row in dataset.orders}
    sale_ids = {row["sale_id"] for row in dataset.sales}

    assert {row["region_id"] for row in dataset.employees} <= region_ids
    assert {row["manager_id"] for row in dataset.employees if row["manager_id"]} <= employee_ids
    assert {row["region_id"] for row in dataset.customers} <= region_ids
    assert {row["category_id"] for row in dataset.products} <= category_ids
    assert {row["customer_id"] for row in dataset.orders} <= customer_ids
    assert {row["employee_id"] for row in dataset.orders} <= employee_ids
    assert {row["order_id"] for row in dataset.sales} <= order_ids
    assert {row["product_id"] for row in dataset.sales} <= product_ids
    assert {row["sale_id"] for row in dataset.returns} <= sale_ids
    assert {row["product_id"] for row in dataset.inventory} <= product_ids
    assert {row["region_id"] for row in dataset.inventory} <= region_ids


def test_orders_respect_the_calendar_and_the_people_involved(dataset: SeedDataset) -> None:
    config = SeedConfig()
    customers = _index(dataset.customers, "customer_id")
    employees = _index(dataset.employees, "employee_id")

    for order in dataset.orders:
        assert config.start_date <= order["order_date"] <= config.end_date
        assert order["ship_date"] >= order["order_date"]
        customer = customers[order["customer_id"]]
        employee = employees[order["employee_id"]]
        assert order["order_date"] >= customer["signup_date"]
        assert order["order_date"] >= employee["hire_date"]
        assert employee["role"] == "Sales Representative"
        assert employee["region_id"] == customer["region_id"]


def test_orders_are_sorted_by_date(dataset: SeedDataset) -> None:
    dates = [order["order_date"] for order in dataset.orders]

    assert dates == sorted(dates)


def test_sale_amounts_are_arithmetically_consistent(dataset: SeedDataset) -> None:
    products = _index(dataset.products, "product_id")

    for sale in dataset.sales:
        product = products[sale["product_id"]]
        assert sale["unit_price"] == product["unit_price"]
        assert sale["revenue"] == round(
            sale["quantity"] * sale["unit_price"] * (1 - sale["discount"]), 2
        )
        assert sale["cost"] == round(sale["quantity"] * product["unit_cost"], 2)
        assert sale["profit"] == round(sale["revenue"] - sale["cost"], 2)


def test_no_product_appears_twice_in_one_order(dataset: SeedDataset) -> None:
    pairs = [(sale["order_id"], sale["product_id"]) for sale in dataset.sales]

    assert len(pairs) == len(set(pairs))


def test_returns_are_consistent_with_their_sales(dataset: SeedDataset) -> None:
    sales = _index(dataset.sales, "sale_id")
    orders = _index(dataset.orders, "order_id")

    for item in dataset.returns:
        sale = sales[item["sale_id"]]
        assert 1 <= item["quantity"] <= sale["quantity"]
        assert 0 <= item["refund_amount"] <= sale["revenue"]
        assert orders[sale["order_id"]]["ship_date"] <= item["return_date"] <= date(2026, 8, 31)


def test_product_prices_are_positive_and_cost_less_than_price(dataset: SeedDataset) -> None:
    for product in dataset.products:
        assert 0 < product["unit_cost"] < product["unit_price"]


def test_a_small_custom_window_is_supported() -> None:
    config = SeedConfig(customer_count=60, start_date=date(2025, 1, 1), end_date=date(2025, 3, 31))

    data = generate_dataset(config)

    assert data.orders
    assert max(order["order_date"] for order in data.orders) <= config.end_date
