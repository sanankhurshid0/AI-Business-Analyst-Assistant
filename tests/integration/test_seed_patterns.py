"""Verify that every business pattern documented in datasets/PATTERNS.md is in the data.

The patterns are planted on purpose so the assistant can discover them. If a
change to the generator breaks one, these tests fail and the documentation must
be updated together with the code.
"""

from typing import Any

from sqlalchemy import Engine, text

FROM_SALES = """
    FROM sales s
    JOIN orders o ON o.order_id = s.order_id
    JOIN products p ON p.product_id = s.product_id
    JOIN categories c ON c.category_id = p.category_id
    JOIN customers cu ON cu.customer_id = o.customer_id
    JOIN regions r ON r.region_id = cu.region_id
"""


def _sum_by(engine: Engine, label: str, measure: str, months: list[str]) -> dict[str, float]:
    """Sum ``measure`` per ``label``, restricted to the given YYYY-MM months."""
    months_sql = ", ".join(f"'{month}'" for month in months)
    query = f"""
        SELECT {label}, SUM({measure}) {FROM_SALES}
        WHERE strftime('%Y-%m', o.order_date) IN ({months_sql})
        GROUP BY 1
    """
    with engine.connect() as connection:
        return {key: float(value) for key, value in connection.execute(text(query)).all()}


def _total(engine: Engine, *months: str) -> float:
    return sum(_sum_by(engine, "1", "s.revenue", list(months)).values())


def _ratio(after: dict[str, float], before: dict[str, float]) -> dict[str, float]:
    return {key: after[key] / before[key] for key in before}


Q1_2025 = ["2025-01", "2025-02", "2025-03"]
Q2_2026 = ["2026-04", "2026-05", "2026-06"]


def test_july_2026_revenue_drops_sharply_and_recovers(seeded_engine: Engine) -> None:
    june, july, august = (_total(seeded_engine, f"2026-0{m}") for m in (6, 7, 8))
    july_2025 = _total(seeded_engine, "2025-07")

    assert july < june * 0.85
    assert july < july_2025
    assert august > july * 1.2


def test_electronics_and_the_west_region_drive_the_july_decline(seeded_engine: Engine) -> None:
    def change(label: str) -> dict[str, float]:
        june = _sum_by(seeded_engine, label, "s.revenue", ["2026-06"])
        july = _sum_by(seeded_engine, label, "s.revenue", ["2026-07"])
        return {key: july[key] - june[key] for key in june}

    by_category, by_region = change("c.name"), change("r.name")

    assert min(by_category, key=lambda key: by_category[key]) == "Electronics"
    assert by_category["Electronics"] < 0.6 * sum(by_category.values())
    assert min(by_region, key=lambda key: by_region[key]) == "West"


def test_furniture_is_the_only_declining_category(seeded_engine: Engine) -> None:
    growth = _ratio(
        _sum_by(seeded_engine, "c.name", "s.revenue", Q2_2026),
        _sum_by(seeded_engine, "c.name", "s.revenue", Q1_2025),
    )

    assert growth["Furniture"] < 0.95
    assert all(value > 1.0 for name, value in growth.items() if name != "Furniture")


def test_home_and_kitchen_is_the_fastest_growing_category(seeded_engine: Engine) -> None:
    growth = _ratio(
        _sum_by(seeded_engine, "c.name", "s.revenue", Q2_2026),
        _sum_by(seeded_engine, "c.name", "s.revenue", Q1_2025),
    )

    assert max(growth, key=lambda key: growth[key]) == "Home & Kitchen"
    assert growth["Home & Kitchen"] > 2.0


def test_south_is_the_underperforming_region(seeded_engine: Engine) -> None:
    all_months = [f"2025-{m:02d}" for m in range(1, 13)] + [f"2026-{m:02d}" for m in range(1, 9)]
    revenue = _sum_by(seeded_engine, "r.name", "s.revenue", all_months)
    growth = _ratio(
        _sum_by(seeded_engine, "r.name", "s.revenue", Q2_2026),
        _sum_by(seeded_engine, "r.name", "s.revenue", Q1_2025),
    )

    assert min(revenue, key=lambda key: revenue[key]) == "South"
    assert min(growth, key=lambda key: growth[key]) == "South"
    assert max(revenue, key=lambda key: revenue[key]) == "West"


def test_holiday_season_peaks_and_january_dips(seeded_engine: Engine) -> None:
    september, october, november, december = (
        _total(seeded_engine, f"2025-{m}") for m in ("09", "10", "11", "12")
    )
    january = _total(seeded_engine, "2026-01")

    assert november > 1.2 * (september + october) / 2
    assert january < 0.75 * december


def test_a_small_group_of_customers_generates_a_large_share_of_revenue(
    seeded_engine: Engine,
) -> None:
    query = """
        SELECT SUM(s.revenue) FROM sales s
        JOIN orders o ON o.order_id = s.order_id
        GROUP BY o.customer_id ORDER BY 1 DESC
    """
    with seeded_engine.connect() as connection:
        revenues = [float(row[0]) for row in connection.execute(text(query)).all()]
    total = sum(revenues)

    assert sum(revenues[: int(len(revenues) * 0.05)]) / total >= 0.25
    assert sum(revenues[: int(len(revenues) * 0.10)]) / total >= 0.35


def test_profit_margins_differ_by_category(seeded_engine: Engine) -> None:
    months = [f"2025-{m:02d}" for m in range(1, 13)]
    profit = _sum_by(seeded_engine, "c.name", "s.profit", months)
    revenue = _sum_by(seeded_engine, "c.name", "s.revenue", months)
    margin = {name: profit[name] / revenue[name] for name in revenue}

    assert min(margin, key=lambda key: margin[key]) == "Electronics"
    assert max(margin, key=lambda key: margin[key]) == "Clothing"
    assert margin["Electronics"] < 0.20 < 0.40 < margin["Clothing"]
    assert max(profit, key=lambda key: profit[key]) == "Electronics"


def test_return_rates_differ_by_category(seeded_engine: Engine) -> None:
    query = """
        SELECT c.name, 1.0 * COUNT(r.return_id) / COUNT(*)
        FROM sales s
        JOIN products p ON p.product_id = s.product_id
        JOIN categories c ON c.category_id = p.category_id
        LEFT JOIN returns r ON r.sale_id = s.sale_id
        GROUP BY c.name
    """
    with seeded_engine.connect() as connection:
        rate: dict[str, Any] = {
            name: float(value) for name, value in connection.execute(text(query))
        }
        overall = connection.execute(
            text("SELECT 1.0 * (SELECT COUNT(*) FROM returns) / COUNT(*) FROM sales")
        ).scalar_one()

    assert max(rate, key=lambda key: rate[key]) == "Clothing"
    assert min(rate, key=lambda key: rate[key]) == "Office Supplies"
    assert 0.03 < overall < 0.10


def test_inventory_has_low_stock_rows_and_overstocked_furniture(seeded_engine: Engine) -> None:
    with seeded_engine.connect() as connection:
        low_share = connection.execute(
            text("SELECT AVG(quantity_on_hand < reorder_level) FROM inventory")
        ).scalar_one()
        rows = connection.execute(
            text(
                """
                SELECT c.name, AVG(1.0 * i.quantity_on_hand / i.reorder_level)
                FROM inventory i
                JOIN products p ON p.product_id = i.product_id
                JOIN categories c ON c.category_id = p.category_id
                GROUP BY c.name
                """
            )
        ).all()
    cover = {name: float(value) for name, value in rows}

    assert 0.04 < low_share < 0.15
    others = [value for name, value in cover.items() if name != "Furniture"]
    assert cover["Furniture"] > 1.3 * max(others)
