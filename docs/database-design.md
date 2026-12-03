# Database design

The database models a retail business: customers place orders, and each order
contains sales lines for products. It is a small star schema, with `sales` as the
fact table.

```mermaid
erDiagram
    regions ||--o{ customers : "has"
    regions ||--o{ employees : "employs"
    regions ||--o{ inventory : "warehouses"
    categories ||--o{ products : "groups"
    employees ||--o{ employees : "manages"
    customers ||--o{ orders : "places"
    employees ||--o{ orders : "handles"
    orders ||--|{ sales : "contains"
    products ||--o{ sales : "sold in"
    products ||--o{ inventory : "stocked as"
    sales ||--o{ returns : "may have"
```

Table and column meanings, and the business definitions, are in
[datasets/DATA_DICTIONARY.md](../datasets/DATA_DICTIONARY.md).

## Design decisions

| Decision | Reason |
|---|---|
| `sales` stores `revenue`, `cost` and `profit` per line | The metrics the assistant is asked about are simple sums, which keeps generated SQL short and reduces mistakes. Tests verify the arithmetic (`revenue = quantity * unit_price * (1 - discount)`, `profit = revenue - cost`). |
| Orders have no region column | A region is a property of the customer, so "revenue by region" needs a join through `orders` and `customers`. This is realistic and gives the Text-to-SQL stage a genuine multi-join question. |
| Returns are a separate table and do not change `sales` | Gross revenue and refunds stay independently queryable. |
| Text columns with `CHECK` constraints instead of database enums | Portable between SQLite and PostgreSQL and simple to migrate. |
| Money columns are `NUMERIC(12,2)`, mapped to Python `float` via `asdecimal=False` for this app's own ORM-mediated reads/writes | Exact decimals in the database; the ORM's own queries get plain floats, avoiding a `Decimal`/SQLite mismatch for code that goes through the mapped columns. This does **not** apply to the read-only analysis pipeline, which runs validated SQL as raw driver text with no SQLAlchemy column typing attached — on PostgreSQL, those raw results come back as `decimal.Decimal` regardless of this setting. See the root `README.md`'s "Important implementation details" for how the analysis layer handles that. |
| Column comments carry business definitions | Phase 4 reads them from the model metadata, so the LLM sees each metric's meaning even on SQLite, which cannot store comments. |
| Constraint and index names follow a fixed naming convention | Migrations are reproducible and constraints can be altered by name. |
| Foreign keys are enforced on SQLite | SQLite ignores them unless `PRAGMA foreign_keys=ON` is set on every connection. The engine factory does this. |
| Rows are inserted with explicit ids | The seeding is deterministic. The application never inserts rows into the retail tables itself (dashboards are the one exception — `dashboards`/`dashboard_widgets` use normal auto-incrementing ids), so PostgreSQL sequences on the retail tables do not matter. |

## Constraints

- **Primary keys** on every table.
- **Foreign keys:** customers and employees to regions, employees to employees (manager), products to categories, orders to customers and employees, sales to orders and products, returns to sales, inventory to products and regions.
- **Unique:** region name, category name, employee email, customer email, product SKU, and one inventory row per product per region.
- **Check constraints:** valid values for segment, role, ship mode and return reason; positive prices, costs and quantities; discount between 0 and 0.8; non-negative revenue, cost, refunds and stock; ship date on or after order date.

## Indexes

Every foreign key column is indexed, plus `orders.order_date` for time-series queries.

| Table | Indexed columns |
|---|---|
| `customers` | `region_id` |
| `employees` | `region_id`, `manager_id` |
| `products` | `category_id` |
| `orders` | `customer_id`, `employee_id`, `order_date` |
| `sales` | `order_id`, `product_id` |
| `returns` | `sale_id` |
| `inventory` | `region_id` (plus the unique `product_id`, `region_id` pair) |

## Migrations

Alembic manages the schema (`backend/database/migrations/`). A test compares the
migrated database with the ORM models, so the two cannot drift apart.

```bash
alembic upgrade head        # create the schema
alembic downgrade base      # remove it
alembic check               # confirm the models match the migrations
```

## Databases

SQLite is the default for development, tests and evaluation; the full automated test
suite runs against it and needs no external database. The schema and migrations use
only portable SQL, and PostgreSQL support is installed with
`pip install -e ".[postgres]"`. The PostgreSQL path has been verified end-to-end
against a live PostgreSQL 16 instance (Phase 11H) — migrations, seeding, schema
discovery, SQL validation, and the analysis pipeline all run correctly against it;
see the root `README.md`'s "Important implementation details" for the one
PostgreSQL-specific behavior difference (`decimal.Decimal` values) that verification
found and fixed. This verification is manual (see the root `README.md`'s "Testing"
section) — it is not part of the default `pytest` run.
