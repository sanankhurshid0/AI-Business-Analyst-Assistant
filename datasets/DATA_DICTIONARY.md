# Data dictionary

The retail database is synthetic. Every name, email and figure is generated, and
no real person or company is represented. Amounts are in US dollars.

## Business definitions

These are the definitions the assistant must follow. Later phases load them into
the schema context so that generated SQL and written insights use the same meaning.

| Term | Definition |
|---|---|
| Revenue | `SUM(sales.revenue)`. Net of line discounts and gross of returns. |
| Cost | `SUM(sales.cost)`. Quantity times the product's unit cost. |
| Profit | `SUM(sales.profit)`, which equals revenue minus cost. Can be negative for a discounted line. |
| Profit margin | Profit divided by revenue. |
| Order date | `orders.order_date`. All "monthly", "yearly" and "by date" questions use it. |
| Region of an order | The region of the customer who placed it (`customers.region_id`). Orders have no region column. |
| Average order value | Revenue divided by the number of distinct orders. |
| Refunds | `SUM(returns.refund_amount)`. Returns never change `sales` rows. |
| Net revenue after returns | Revenue minus refunds. |
| Return rate | Returned sale lines divided by sold lines (`COUNT(returns) / COUNT(sales)`). A unit-based rate must be asked for explicitly. |
| Low stock | An inventory row where `quantity_on_hand < reorder_level`. |
| Data window | Orders run from 2025-01-01 to 2026-08-31. "Today" for relative dates is 2026-08-31. |

## Tables

### `regions`

A sales region.

| Column | Type | Description |
|---|---|---|
| `region_id` | integer, primary key | Region identifier. |
| `name` | text, unique | West, East, Central or South. |
| `country` | text | Country the region belongs to. |

### `categories`

A top-level product category.

| Column | Type | Description |
|---|---|---|
| `category_id` | integer, primary key | Category identifier. |
| `name` | text, unique | Electronics, Furniture, Office Supplies, Clothing, Home & Kitchen or Sports & Outdoors. |
| `description` | text | Short description of what the category contains. |

### `employees`

Sales staff. Each region has one manager and several representatives.

| Column | Type | Description |
|---|---|---|
| `employee_id` | integer, primary key | Employee identifier. |
| `first_name` | text | First name. |
| `last_name` | text | Last name. |
| `email` | text, unique | Work email address. |
| `role` | text | `Sales Representative` or `Regional Sales Manager`. |
| `region_id` | integer, foreign key to `regions` | Region the employee works in. |
| `manager_id` | integer, foreign key to `employees`, nullable | The employee's manager. Empty for regional managers. |
| `hire_date` | date | Date the employee was hired. Orders are only assigned to hired representatives. |

### `customers`

| Column | Type | Description |
|---|---|---|
| `customer_id` | integer, primary key | Customer identifier. |
| `first_name` | text | First name. |
| `last_name` | text | Last name. |
| `email` | text, unique | Email address. |
| `segment` | text | `Consumer`, `Corporate` or `Small Business`. |
| `region_id` | integer, foreign key to `regions` | The customer's region, and therefore the region of all their orders. |
| `city` | text | City. |
| `state` | text | State. |
| `signup_date` | date | Date the customer registered. A customer never orders before this date. |

### `products`

| Column | Type | Description |
|---|---|---|
| `product_id` | integer, primary key | Product identifier. |
| `sku` | text, unique | Stock keeping unit, for example `ELE-001`. |
| `name` | text | Product name. |
| `category_id` | integer, foreign key to `categories` | The product's category. |
| `sub_category` | text | Finer grouping inside the category, such as Phones or Chairs. |
| `unit_price` | decimal(12,2) | List price per unit. |
| `unit_cost` | decimal(12,2) | Cost to the business per unit. |
| `is_active` | boolean | Whether the product is currently sold. |

### `orders`

An order header. The items are in `sales`.

| Column | Type | Description |
|---|---|---|
| `order_id` | integer, primary key | Order identifier. |
| `customer_id` | integer, foreign key to `customers` | Who placed the order. |
| `employee_id` | integer, foreign key to `employees` | The sales representative who handled it. |
| `order_date` | date | Date the order was placed. |
| `ship_date` | date | Date it shipped. Never before `order_date`. |
| `ship_mode` | text | `Standard`, `Second Class`, `Express` or `Same Day`. |

### `sales`

The fact table: one row per order line.

| Column | Type | Description |
|---|---|---|
| `sale_id` | integer, primary key | Line identifier. |
| `order_id` | integer, foreign key to `orders` | The order the line belongs to. |
| `product_id` | integer, foreign key to `products` | The product sold. |
| `quantity` | integer | Units sold. Always positive. |
| `unit_price` | decimal(12,2) | List price per unit at the time of sale. |
| `discount` | decimal(4,2) | Discount fraction between 0 and 0.8. A value of 0.10 means 10% off. |
| `revenue` | decimal(12,2) | Net revenue: quantity times unit price times one minus discount. |
| `cost` | decimal(12,2) | Total cost: quantity times the product's unit cost. |
| `profit` | decimal(12,2) | Profit: revenue minus cost. |

### `returns`

A customer return of part or all of a sale line.

| Column | Type | Description |
|---|---|---|
| `return_id` | integer, primary key | Return identifier. |
| `sale_id` | integer, foreign key to `sales` | The line being returned. |
| `return_date` | date | Date the return was processed. |
| `quantity` | integer | Units returned. Never more than the units sold. |
| `reason` | text | Defective, Wrong Item, Changed Mind, Damaged in Transit or Not as Described. |
| `refund_amount` | decimal(12,2) | Amount refunded to the customer. |

### `inventory`

Current stock of a product in a regional warehouse (one snapshot, as of 2026-08-31).

| Column | Type | Description |
|---|---|---|
| `inventory_id` | integer, primary key | Inventory row identifier. |
| `product_id` | integer, foreign key to `products` | The product held. |
| `region_id` | integer, foreign key to `regions` | The warehouse's region. Each product appears once per region. |
| `quantity_on_hand` | integer | Units currently in stock. |
| `reorder_level` | integer | Restock when `quantity_on_hand` falls below this. |
| `last_restocked_date` | date | Date of the last restock. |

## Application tables

These two tables (Phase 11) hold this application's own saved-dashboard
configuration — not retail data. They are **excluded from business-schema
discovery** (`backend/repositories/schema_repository.py:EXCLUDED_TABLES`), so
they never appear in the Schema Explorer, are never sent to the LLM as schema
context, and are never queryable through Text-to-SQL or the analysis
pipeline. They are documented here only so the data dictionary accounts for
every table the ORM defines (see `tests/unit/test_data_dictionary.py`), not
because they are part of the business schema above.

### `dashboards`

A named collection of saved questions, rendered as widgets when opened.

| Column | Type | Description |
|---|---|---|
| `id` | integer, primary key | Dashboard identifier. |
| `name` | text | Display name, chosen by whoever created it. |
| `created_at` | timestamp | When the dashboard was created. |
| `updated_at` | timestamp | When the dashboard was last modified. |

### `dashboard_widgets`

One saved question on a dashboard. Re-run live through
`POST /api/v1/analysis/execute` each time its dashboard is opened — no
analysis result, chart, or query row is stored here.

| Column | Type | Description |
|---|---|---|
| `id` | integer, primary key | Widget identifier. |
| `dashboard_id` | integer, foreign key to `dashboards` | The dashboard this widget belongs to. Deleting the dashboard deletes its widgets. |
| `position` | integer | 0-based display order within the dashboard. |
| `title` | text | Display title for the widget. |
| `question` | text | The natural-language question re-run on open. |
| `created_at` | timestamp | When the widget was added. |
