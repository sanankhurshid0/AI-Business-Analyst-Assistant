"""Business patterns planted in the dataset.

Every knob that shapes the data lives here so the generator stays generic and
``datasets/PATTERNS.md`` can document exactly what was planted. These values are
ground truth for tests and evaluation; they must never be shown to the LLM.
"""

from dataclasses import dataclass
from datetime import date

# --- Overall demand -------------------------------------------------------------
GROWTH_PER_MONTH = 0.008  # baseline order growth on top of new-customer growth

ORDER_SEASONALITY: dict[int, float] = {
    1: 0.85, 2: 0.85, 3: 0.95, 4: 0.95, 5: 1.00, 6: 1.00,
    7: 1.00, 8: 1.05, 9: 1.05, 10: 1.10, 11: 1.35, 12: 1.30,
}  # fmt: skip

# Extra seasonality of a category's share of order lines (month -> multiplier).
CATEGORY_SEASONALITY: dict[str, dict[int, float]] = {
    "Electronics": {10: 1.10, 11: 1.40, 12: 1.25},
    "Clothing": {1: 0.90, 11: 1.30, 12: 1.30},
    "Sports & Outdoors": {5: 1.20, 6: 1.30, 7: 1.30, 8: 1.20},
    "Office Supplies": {1: 1.10, 8: 1.25, 9: 1.25},
}

# --- Category trends (compounded monthly on a category's share of lines) --------
CATEGORY_TREND_PER_MONTH: dict[str, float] = {
    "Furniture": -0.045,  # declining category
    "Home & Kitchen": 0.035,  # high-growth category
}

# --- Returns ---------------------------------------------------------------------
CATEGORY_RETURN_RATE: dict[str, float] = {
    "Electronics": 0.09,
    "Furniture": 0.03,
    "Office Supplies": 0.02,
    "Clothing": 0.12,
    "Home & Kitchen": 0.05,
    "Sports & Outdoors": 0.06,
}

# --- Regions ---------------------------------------------------------------------
REGION_CUSTOMER_WEIGHTS: dict[str, float] = {
    "West": 0.34,
    "East": 0.27,
    "Central": 0.23,
    "South": 0.16,
}
REGION_ACTIVITY: dict[str, float] = {"South": 0.75}  # underperforming region buys less often
SOUTH_DECLINE_PER_MONTH = 0.012  # share of South orders lost per month...
SOUTH_MIN_KEEP = 0.70  # ...down to this floor

# --- Customers -------------------------------------------------------------------
SEGMENT_WEIGHTS: dict[str, float] = {"Consumer": 0.52, "Corporate": 0.30, "Small Business": 0.18}
VIP_FRACTION = 0.05  # high-value customers (not flagged anywhere in the data)
VIP_ACTIVITY_MULTIPLIER = 6.0
PRE_WINDOW_SIGNUP_SHARE = 0.72  # customers who signed up before the data window


@dataclass(frozen=True)
class MonthShock:
    """A one-month demand shock, implemented by thinning generated orders and lines."""

    month_start: date
    volume_drop: float  # chance any order is lost
    west_order_drop: float  # additional chance an order from a West customer is lost
    electronics_line_drop: float  # chance an Electronics line item is lost


JULY_2026_DECLINE = MonthShock(
    month_start=date(2026, 7, 1),
    volume_drop=0.05,
    west_order_drop=0.35,
    electronics_line_drop=0.20,
)

# --- Inventory -------------------------------------------------------------------
LOW_STOCK_SHARE = 0.10  # share of inventory rows below their reorder level
OVERSTOCK_CATEGORY = "Furniture"  # slow-moving category holds extra stock
OVERSTOCK_FACTOR = 1.8

# --- Order structure (shape of individual orders, not business patterns) ---------
BASKET_SIZE_WEIGHTS: dict[int, float] = {1: 0.45, 2: 0.27, 3: 0.16, 4: 0.08, 5: 0.04}
VIP_EXTRA_LINES = 1  # high-value customers buy bigger baskets
PRODUCT_POPULARITY_EXPONENT = 0.8  # product weight = 1 / (catalog rank + 1) ** exponent

QUANTITY_WEIGHTS: dict[int, float] = {1: 0.62, 2: 0.24, 3: 0.09, 4: 0.05}
HIGH_TICKET_PRICE = 200.0  # products at or above this price are rarely bought in bulk
HIGH_TICKET_QUANTITY_WEIGHTS: dict[int, float] = {1: 0.88, 2: 0.10, 3: 0.02}

DISCOUNT_WEIGHTS: dict[float, float] = {0.0: 0.55, 0.05: 0.15, 0.10: 0.15, 0.15: 0.08, 0.20: 0.07}
FESTIVE_MONTHS = frozenset({11, 12})  # deeper discounting during the holiday peak
FESTIVE_DISCOUNT_WEIGHTS: dict[float, float] = {
    0.0: 0.25, 0.05: 0.15, 0.10: 0.25, 0.15: 0.20, 0.20: 0.15,
}  # fmt: skip

SHIP_MODE_WEIGHTS: dict[str, float] = {
    "Standard": 0.60,
    "Second Class": 0.20,
    "Express": 0.15,
    "Same Day": 0.05,
}
SHIP_LAG_DAYS: dict[str, tuple[int, int]] = {
    "Standard": (4, 7),
    "Second Class": (3, 5),
    "Express": (1, 3),
    "Same Day": (0, 0),
}
RETURN_WINDOW_DAYS = (3, 30)  # days between shipment and return
