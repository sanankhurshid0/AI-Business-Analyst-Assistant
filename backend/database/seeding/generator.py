"""Deterministic generator for the retail sales dataset.

Pure Python: no database access. The same ``SeedConfig`` always yields the same
rows, which keeps tests, evaluation and demos reproducible. Every business
pattern is driven by ``patterns.py``; the reference data comes from ``catalog.py``.
"""

import math
import random
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from backend.database.seeding import patterns
from backend.database.seeding.catalog import (
    CATEGORIES,
    FIRST_NAMES,
    LAST_NAMES,
    REGIONS,
)

Row = dict[str, Any]

MANAGER_ROLE = "Regional Sales Manager"
REP_ROLE = "Sales Representative"


@dataclass(frozen=True)
class SeedConfig:
    """Size and time window of the generated dataset."""

    seed: int = 42
    start_date: date = date(2025, 1, 1)
    end_date: date = date(2026, 8, 31)
    customer_count: int = 1800
    reps_per_region: int = 5
    base_monthly_order_rate: float = 0.32  # orders per customer per month, before adjustments
    country: str = "United States"


@dataclass
class SeedDataset:
    """Generated rows for every table, keyed by column name."""

    regions: list[Row]
    categories: list[Row]
    employees: list[Row]
    customers: list[Row]
    products: list[Row]
    orders: list[Row]
    sales: list[Row]
    returns: list[Row]
    inventory: list[Row]

    def tables(self) -> list[tuple[str, list[Row]]]:
        """Return ``(table name, rows)`` pairs in foreign-key dependency order."""
        return [
            ("regions", self.regions),
            ("categories", self.categories),
            ("employees", self.employees),
            ("customers", self.customers),
            ("products", self.products),
            ("orders", self.orders),
            ("sales", self.sales),
            ("returns", self.returns),
            ("inventory", self.inventory),
        ]

    def counts(self) -> dict[str, int]:
        """Row count per table."""
        return {name: len(rows) for name, rows in self.tables()}


@dataclass
class _Line:
    product_id: int
    quantity: int
    unit_price: float
    discount: float
    revenue: float
    cost: float


@dataclass
class _PendingOrder:
    customer_id: int
    employee_id: int
    order_date: date
    ship_date: date
    ship_mode: str
    lines: list[_Line]


def generate_dataset(config: SeedConfig | None = None) -> SeedDataset:
    """Generate the full dataset for ``config`` (defaults to ``SeedConfig()``)."""
    config = config or SeedConfig()
    rng = random.Random(config.seed)

    regions = _build_regions(config)
    categories = _build_categories()
    products = _build_products(rng)
    employees = _build_employees(rng, config, regions)
    customers, vip_ids = _build_customers(rng, config, regions)
    orders, sales = _build_orders_and_sales(
        rng, config, regions, customers, vip_ids, employees, products
    )
    returns = _build_returns(rng, config, orders, sales, products)
    inventory = _build_inventory(rng, config, regions, products)

    return SeedDataset(
        regions=regions,
        categories=categories,
        employees=employees,
        customers=customers,
        products=products,
        orders=orders,
        sales=sales,
        returns=returns,
        inventory=inventory,
    )


# --- Reference tables ------------------------------------------------------------


def _build_regions(config: SeedConfig) -> list[Row]:
    return [
        {"region_id": index, "name": name, "country": config.country}
        for index, (name, _cities) in enumerate(REGIONS, start=1)
    ]


def _build_categories() -> list[Row]:
    return [
        {"category_id": index, "name": spec.name, "description": spec.description}
        for index, spec in enumerate(CATEGORIES, start=1)
    ]


def _build_products(rng: random.Random) -> list[Row]:
    products: list[Row] = []
    for category_id, spec in enumerate(CATEGORIES, start=1):
        for rank, product in enumerate(spec.products, start=1):
            margin = rng.uniform(spec.margin_low, spec.margin_high)
            products.append(
                {
                    "product_id": len(products) + 1,
                    "sku": f"{spec.sku_prefix}-{rank:03d}",
                    "name": product.name,
                    "category_id": category_id,
                    "sub_category": product.sub_category,
                    "unit_price": product.price,
                    "unit_cost": round(product.price * (1 - margin), 2),
                    "is_active": True,
                }
            )
    return products


# --- People ----------------------------------------------------------------------


def _build_employees(rng: random.Random, config: SeedConfig, regions: list[Row]) -> list[Row]:
    employees: list[Row] = []

    def add(region_id: int, role: str, manager_id: int | None, hire_date: date) -> int:
        employee_id = len(employees) + 1
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        employees.append(
            {
                "employee_id": employee_id,
                "first_name": first,
                "last_name": last,
                "email": f"{first}.{last}{employee_id}@retailco.example".lower(),
                "role": role,
                "region_id": region_id,
                "manager_id": manager_id,
                "hire_date": hire_date,
            }
        )
        return employee_id

    for region in regions:
        manager_id = add(
            region["region_id"],
            MANAGER_ROLE,
            None,
            _random_date(rng, date(2018, 1, 1), date(2021, 12, 31)),
        )
        for index in range(config.reps_per_region):
            joins_during_window = index == config.reps_per_region - 1 and config.reps_per_region > 3
            if joins_during_window:
                hired = _random_date(
                    rng,
                    config.start_date + timedelta(days=90),
                    config.start_date + timedelta(days=300),
                )
            else:
                hired = _random_date(rng, date(2019, 1, 1), config.start_date - timedelta(days=30))
            add(region["region_id"], REP_ROLE, manager_id, hired)
    return employees


def _build_customers(
    rng: random.Random, config: SeedConfig, regions: list[Row]
) -> tuple[list[Row], set[int]]:
    region_ids = [region["region_id"] for region in regions]
    region_weights = [patterns.REGION_CUSTOMER_WEIGHTS[region["name"]] for region in regions]
    cities_by_region = {index: cities for index, (_name, cities) in enumerate(REGIONS, start=1)}
    segments = list(patterns.SEGMENT_WEIGHTS)
    segment_weights = list(patterns.SEGMENT_WEIGHTS.values())
    window_last_signup = config.end_date - timedelta(days=30)

    customers: list[Row] = []
    for customer_id in range(1, config.customer_count + 1):
        region_id = rng.choices(region_ids, weights=region_weights)[0]
        city, state = rng.choice(cities_by_region[region_id])
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        if rng.random() < patterns.PRE_WINDOW_SIGNUP_SHARE:
            signup = _random_date(
                rng,
                config.start_date - timedelta(days=730),
                config.start_date - timedelta(days=1),
            )
        else:
            signup = _random_date(rng, config.start_date, window_last_signup)
        customers.append(
            {
                "customer_id": customer_id,
                "first_name": first,
                "last_name": last,
                "email": f"{first}.{last}{customer_id}@example.com".lower(),
                "segment": rng.choices(segments, weights=segment_weights)[0],
                "region_id": region_id,
                "city": city,
                "state": state,
                "signup_date": signup,
            }
        )

    vip_count = round(config.customer_count * patterns.VIP_FRACTION)
    vip_ids = set(rng.sample(range(1, config.customer_count + 1), k=vip_count))
    return customers, vip_ids


# --- Orders and sales ------------------------------------------------------------


def _build_orders_and_sales(
    rng: random.Random,
    config: SeedConfig,
    regions: list[Row],
    customers: list[Row],
    vip_ids: set[int],
    employees: list[Row],
    products: list[Row],
) -> tuple[list[Row], list[Row]]:
    region_names = {region["region_id"]: region["name"] for region in regions}
    reps_by_region: dict[int, list[Row]] = {region["region_id"]: [] for region in regions}
    for employee in employees:
        if employee["role"] == REP_ROLE:
            reps_by_region[employee["region_id"]].append(employee)

    products_by_category: dict[int, list[Row]] = {}
    for product in products:
        products_by_category.setdefault(product["category_id"], []).append(product)
    popularity = {
        category_id: [
            1 / (rank + 1) ** patterns.PRODUCT_POPULARITY_EXPONENT for rank in range(len(items))
        ]
        for category_id, items in products_by_category.items()
    }

    shock = patterns.JULY_2026_DECLINE
    electronics_id = _category_id("Electronics")
    pending: list[_PendingOrder] = []

    for month_index, month_start in enumerate(_month_starts(config.start_date, config.end_date)):
        month_end = min(_month_end(month_start), config.end_date)
        in_shock_month = month_start == shock.month_start
        category_weights = _category_weights(month_index, month_start.month)
        south_keep = max(
            patterns.SOUTH_MIN_KEEP, 1 - patterns.SOUTH_DECLINE_PER_MONTH * month_index
        )
        season = patterns.ORDER_SEASONALITY[month_start.month]
        growth = (1 + patterns.GROWTH_PER_MONTH) ** month_index

        for customer in customers:
            if customer["signup_date"] > month_end:
                continue
            region_name = region_names[customer["region_id"]]
            is_vip = customer["customer_id"] in vip_ids
            rate = config.base_monthly_order_rate * season * growth
            rate *= patterns.REGION_ACTIVITY.get(region_name, 1.0)
            if is_vip:
                rate *= patterns.VIP_ACTIVITY_MULTIPLIER

            for _ in range(_poisson(rng, rate)):
                if region_name == "South" and rng.random() > south_keep:
                    continue
                if in_shock_month:
                    if rng.random() < shock.volume_drop:
                        continue
                    if region_name == "West" and rng.random() < shock.west_order_drop:
                        continue

                order_date = _random_date(
                    rng, max(month_start, customer["signup_date"], config.start_date), month_end
                )
                lines = _build_lines(
                    rng,
                    category_weights,
                    products_by_category,
                    popularity,
                    order_date,
                    is_vip,
                    drop_electronics=shock.electronics_line_drop if in_shock_month else 0.0,
                    electronics_id=electronics_id,
                )
                if not lines:
                    continue

                eligible = [
                    rep
                    for rep in reps_by_region[customer["region_id"]]
                    if rep["hire_date"] <= order_date
                ]
                mode = rng.choices(
                    list(patterns.SHIP_MODE_WEIGHTS),
                    weights=list(patterns.SHIP_MODE_WEIGHTS.values()),
                )[0]
                low, high = patterns.SHIP_LAG_DAYS[mode]
                pending.append(
                    _PendingOrder(
                        customer_id=customer["customer_id"],
                        employee_id=rng.choice(eligible)["employee_id"],
                        order_date=order_date,
                        ship_date=order_date + timedelta(days=rng.randint(low, high)),
                        ship_mode=mode,
                        lines=lines,
                    )
                )

    pending.sort(key=lambda order: (order.order_date, order.customer_id))

    orders: list[Row] = []
    sales: list[Row] = []
    for order_id, order in enumerate(pending, start=1):
        orders.append(
            {
                "order_id": order_id,
                "customer_id": order.customer_id,
                "employee_id": order.employee_id,
                "order_date": order.order_date,
                "ship_date": order.ship_date,
                "ship_mode": order.ship_mode,
            }
        )
        for line in order.lines:
            sales.append(
                {
                    "sale_id": len(sales) + 1,
                    "order_id": order_id,
                    "product_id": line.product_id,
                    "quantity": line.quantity,
                    "unit_price": line.unit_price,
                    "discount": line.discount,
                    "revenue": line.revenue,
                    "cost": line.cost,
                    "profit": round(line.revenue - line.cost, 2),
                }
            )
    return orders, sales


def _build_lines(
    rng: random.Random,
    category_weights: list[float],
    products_by_category: dict[int, list[Row]],
    popularity: dict[int, list[float]],
    order_date: date,
    is_vip: bool,
    *,
    drop_electronics: float,
    electronics_id: int,
) -> list[_Line]:
    basket = rng.choices(
        list(patterns.BASKET_SIZE_WEIGHTS), weights=list(patterns.BASKET_SIZE_WEIGHTS.values())
    )[0]
    if is_vip:
        basket += patterns.VIP_EXTRA_LINES

    festive = order_date.month in patterns.FESTIVE_MONTHS
    discount_table = patterns.FESTIVE_DISCOUNT_WEIGHTS if festive else patterns.DISCOUNT_WEIGHTS

    lines: list[_Line] = []
    chosen: set[int] = set()
    category_ids = list(range(1, len(CATEGORIES) + 1))
    for _ in range(basket):
        category_id = rng.choices(category_ids, weights=category_weights)[0]
        if category_id == electronics_id and rng.random() < drop_electronics:
            continue
        product = rng.choices(products_by_category[category_id], weights=popularity[category_id])[0]
        if product["product_id"] in chosen:
            continue
        chosen.add(product["product_id"])

        if product["unit_price"] >= patterns.HIGH_TICKET_PRICE:
            quantity_table = patterns.HIGH_TICKET_QUANTITY_WEIGHTS
        else:
            quantity_table = patterns.QUANTITY_WEIGHTS
        quantity = rng.choices(list(quantity_table), weights=list(quantity_table.values()))[0]
        discount = rng.choices(list(discount_table), weights=list(discount_table.values()))[0]

        unit_price = product["unit_price"]
        revenue = round(quantity * unit_price * (1 - discount), 2)
        lines.append(
            _Line(
                product_id=product["product_id"],
                quantity=quantity,
                unit_price=unit_price,
                discount=discount,
                revenue=revenue,
                cost=round(quantity * product["unit_cost"], 2),
            )
        )
    return lines


def _category_weights(month_index: int, month: int) -> list[float]:
    """Relative share of order lines per category for one month."""
    weights = []
    for spec in CATEGORIES:
        trend = (1 + patterns.CATEGORY_TREND_PER_MONTH.get(spec.name, 0.0)) ** month_index
        season = patterns.CATEGORY_SEASONALITY.get(spec.name, {}).get(month, 1.0)
        weights.append(spec.line_share * trend * season)
    return weights


def _category_id(name: str) -> int:
    for index, spec in enumerate(CATEGORIES, start=1):
        if spec.name == name:
            return index
    raise ValueError(f"Unknown category: {name}")


# --- Returns and inventory -------------------------------------------------------


def _build_returns(
    rng: random.Random,
    config: SeedConfig,
    orders: list[Row],
    sales: list[Row],
    products: list[Row],
) -> list[Row]:
    ship_date_by_order = {order["order_id"]: order["ship_date"] for order in orders}
    category_by_product = {product["product_id"]: product["category_id"] for product in products}
    window_low, window_high = patterns.RETURN_WINDOW_DAYS

    returns: list[Row] = []
    for sale in sales:
        spec = CATEGORIES[category_by_product[sale["product_id"]] - 1]
        if rng.random() >= patterns.CATEGORY_RETURN_RATE[spec.name]:
            continue
        return_date = ship_date_by_order[sale["order_id"]] + timedelta(
            days=rng.randint(window_low, window_high)
        )
        if return_date > config.end_date:
            continue
        quantity = rng.randint(1, sale["quantity"])
        reasons = [reason for reason, _weight in spec.return_reasons]
        weights = [weight for _reason, weight in spec.return_reasons]
        returns.append(
            {
                "return_id": len(returns) + 1,
                "sale_id": sale["sale_id"],
                "return_date": return_date,
                "quantity": quantity,
                "reason": rng.choices(reasons, weights=weights)[0],
                "refund_amount": round(sale["revenue"] * quantity / sale["quantity"], 2),
            }
        )
    return returns


def _build_inventory(
    rng: random.Random, config: SeedConfig, regions: list[Row], products: list[Row]
) -> list[Row]:
    inventory: list[Row] = []
    for product in products:
        category = CATEGORIES[product["category_id"] - 1]
        # Cheap items are stocked deep, expensive items shallow.
        base_stock = 3000 / product["unit_price"] ** 0.6
        for region in regions:
            reorder_level = max(5, int(base_stock * 0.25))
            quantity = int(base_stock * rng.uniform(0.6, 1.4))
            if category.name == patterns.OVERSTOCK_CATEGORY:
                quantity = int(quantity * patterns.OVERSTOCK_FACTOR)
            if rng.random() < patterns.LOW_STOCK_SHARE:
                quantity = rng.randint(0, reorder_level - 1)
            inventory.append(
                {
                    "inventory_id": len(inventory) + 1,
                    "product_id": product["product_id"],
                    "region_id": region["region_id"],
                    "quantity_on_hand": quantity,
                    "reorder_level": reorder_level,
                    "last_restocked_date": config.end_date - timedelta(days=rng.randint(1, 75)),
                }
            )
    return inventory


# --- Helpers ---------------------------------------------------------------------


def _poisson(rng: random.Random, rate: float) -> int:
    """Sample a Poisson-distributed count (Knuth's algorithm; fine for small rates)."""
    limit = math.exp(-rate)
    count = 0
    product = rng.random()
    while product > limit:
        count += 1
        product *= rng.random()
    return count


def _random_date(rng: random.Random, low: date, high: date) -> date:
    return low + timedelta(days=rng.randint(0, (high - low).days))


def _month_starts(start: date, end: date) -> list[date]:
    months: list[date] = []
    current = date(start.year, start.month, 1)
    while current <= end:
        months.append(current)
        current = date(current.year + (current.month == 12), current.month % 12 + 1, 1)
    return months


def _month_end(month_start: date) -> date:
    next_month = date(month_start.year + (month_start.month == 12), month_start.month % 12 + 1, 1)
    return next_month - timedelta(days=1)
