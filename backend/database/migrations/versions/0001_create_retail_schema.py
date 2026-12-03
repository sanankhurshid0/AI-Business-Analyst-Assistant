"""create retail schema

Revision ID: 0001
Revises:
Create Date: 2026-09-20 08:32:07.832633
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=False),
        sa.PrimaryKeyConstraint("category_id", name=op.f("pk_categories")),
        sa.UniqueConstraint("name", name=op.f("uq_categories_name")),
    )
    op.create_table(
        "regions",
        sa.Column("region_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("country", sa.String(length=60), nullable=False),
        sa.PrimaryKeyConstraint("region_id", name=op.f("pk_regions")),
        sa.UniqueConstraint("name", name=op.f("uq_regions_name")),
    )
    op.create_table(
        "customers",
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("first_name", sa.String(length=50), nullable=False),
        sa.Column("last_name", sa.String(length=50), nullable=False),
        sa.Column("email", sa.String(length=120), nullable=False),
        sa.Column(
            "segment",
            sa.String(length=20),
            nullable=False,
            comment="Consumer, Corporate or Small Business",
        ),
        sa.Column("region_id", sa.Integer(), nullable=False),
        sa.Column("city", sa.String(length=80), nullable=False),
        sa.Column("state", sa.String(length=50), nullable=False),
        sa.Column("signup_date", sa.Date(), nullable=False),
        sa.CheckConstraint(
            "segment IN ('Consumer', 'Corporate', 'Small Business')",
            name=op.f("ck_customers_segment_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["region_id"], ["regions.region_id"], name=op.f("fk_customers_region_id_regions")
        ),
        sa.PrimaryKeyConstraint("customer_id", name=op.f("pk_customers")),
        sa.UniqueConstraint("email", name=op.f("uq_customers_email")),
    )
    with op.batch_alter_table("customers", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_customers_region_id"), ["region_id"], unique=False)

    op.create_table(
        "employees",
        sa.Column("employee_id", sa.Integer(), nullable=False),
        sa.Column("first_name", sa.String(length=50), nullable=False),
        sa.Column("last_name", sa.String(length=50), nullable=False),
        sa.Column("email", sa.String(length=120), nullable=False),
        sa.Column("role", sa.String(length=40), nullable=False),
        sa.Column("region_id", sa.Integer(), nullable=False),
        sa.Column("manager_id", sa.Integer(), nullable=True),
        sa.Column("hire_date", sa.Date(), nullable=False),
        sa.CheckConstraint(
            "role IN ('Sales Representative', 'Regional Sales Manager')",
            name=op.f("ck_employees_role_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["manager_id"],
            ["employees.employee_id"],
            name=op.f("fk_employees_manager_id_employees"),
        ),
        sa.ForeignKeyConstraint(
            ["region_id"], ["regions.region_id"], name=op.f("fk_employees_region_id_regions")
        ),
        sa.PrimaryKeyConstraint("employee_id", name=op.f("pk_employees")),
        sa.UniqueConstraint("email", name=op.f("uq_employees_email")),
    )
    with op.batch_alter_table("employees", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_employees_manager_id"), ["manager_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_employees_region_id"), ["region_id"], unique=False)

    op.create_table(
        "products",
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("sku", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("sub_category", sa.String(length=60), nullable=False),
        sa.Column(
            "unit_price",
            sa.Numeric(precision=12, scale=2, asdecimal=False),
            nullable=False,
            comment="List price per unit",
        ),
        sa.Column(
            "unit_cost",
            sa.Numeric(precision=12, scale=2, asdecimal=False),
            nullable=False,
            comment="Cost to the business per unit",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.CheckConstraint("unit_cost > 0", name=op.f("ck_products_unit_cost_positive")),
        sa.CheckConstraint("unit_price > 0", name=op.f("ck_products_unit_price_positive")),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.category_id"],
            name=op.f("fk_products_category_id_categories"),
        ),
        sa.PrimaryKeyConstraint("product_id", name=op.f("pk_products")),
        sa.UniqueConstraint("sku", name=op.f("uq_products_sku")),
    )
    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_products_category_id"), ["category_id"], unique=False)

    op.create_table(
        "inventory",
        sa.Column("inventory_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("region_id", sa.Integer(), nullable=False),
        sa.Column("quantity_on_hand", sa.Integer(), nullable=False),
        sa.Column(
            "reorder_level",
            sa.Integer(),
            nullable=False,
            comment="Restock when quantity_on_hand falls below",
        ),
        sa.Column("last_restocked_date", sa.Date(), nullable=False),
        sa.CheckConstraint(
            "quantity_on_hand >= 0", name=op.f("ck_inventory_quantity_non_negative")
        ),
        sa.CheckConstraint(
            "reorder_level >= 0", name=op.f("ck_inventory_reorder_level_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.product_id"], name=op.f("fk_inventory_product_id_products")
        ),
        sa.ForeignKeyConstraint(
            ["region_id"], ["regions.region_id"], name=op.f("fk_inventory_region_id_regions")
        ),
        sa.PrimaryKeyConstraint("inventory_id", name=op.f("pk_inventory")),
        sa.UniqueConstraint("product_id", "region_id", name="uq_inventory_product_id_region_id"),
    )
    with op.batch_alter_table("inventory", schema=None) as batch_op:
        batch_op.create_index("ix_inventory_region_id", ["region_id"], unique=False)

    op.create_table(
        "orders",
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.Integer(), nullable=False),
        sa.Column("employee_id", sa.Integer(), nullable=False, comment="Sales representative"),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("ship_date", sa.Date(), nullable=False),
        sa.Column("ship_mode", sa.String(length=20), nullable=False),
        sa.CheckConstraint(
            "ship_mode IN ('Standard', 'Second Class', 'Express', 'Same Day')",
            name=op.f("ck_orders_ship_mode_valid"),
        ),
        sa.CheckConstraint("ship_date >= order_date", name=op.f("ck_orders_ship_after_order")),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["customers.customer_id"], name=op.f("fk_orders_customer_id_customers")
        ),
        sa.ForeignKeyConstraint(
            ["employee_id"], ["employees.employee_id"], name=op.f("fk_orders_employee_id_employees")
        ),
        sa.PrimaryKeyConstraint("order_id", name=op.f("pk_orders")),
    )
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_orders_customer_id"), ["customer_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_orders_employee_id"), ["employee_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_orders_order_date"), ["order_date"], unique=False)

    op.create_table(
        "sales",
        sa.Column("sale_id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column(
            "unit_price",
            sa.Numeric(precision=12, scale=2, asdecimal=False),
            nullable=False,
            comment="List price per unit at time of sale",
        ),
        sa.Column(
            "discount",
            sa.Numeric(precision=4, scale=2, asdecimal=False),
            nullable=False,
            comment="Discount fraction, 0.10 means 10% off",
        ),
        sa.Column(
            "revenue",
            sa.Numeric(precision=12, scale=2, asdecimal=False),
            nullable=False,
            comment="Net revenue = quantity * unit_price * (1 - discount)",
        ),
        sa.Column(
            "cost",
            sa.Numeric(precision=12, scale=2, asdecimal=False),
            nullable=False,
            comment="Total cost = quantity * product unit_cost",
        ),
        sa.Column(
            "profit",
            sa.Numeric(precision=12, scale=2, asdecimal=False),
            nullable=False,
            comment="Profit = revenue - cost",
        ),
        sa.CheckConstraint("cost >= 0", name=op.f("ck_sales_cost_non_negative")),
        sa.CheckConstraint(
            "discount >= 0 AND discount <= 0.8", name=op.f("ck_sales_discount_range")
        ),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_sales_quantity_positive")),
        sa.CheckConstraint("revenue >= 0", name=op.f("ck_sales_revenue_non_negative")),
        sa.CheckConstraint("unit_price > 0", name=op.f("ck_sales_unit_price_positive")),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.order_id"], name=op.f("fk_sales_order_id_orders")
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.product_id"], name=op.f("fk_sales_product_id_products")
        ),
        sa.PrimaryKeyConstraint("sale_id", name=op.f("pk_sales")),
    )
    with op.batch_alter_table("sales", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_sales_order_id"), ["order_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_sales_product_id"), ["product_id"], unique=False)

    op.create_table(
        "returns",
        sa.Column("return_id", sa.Integer(), nullable=False),
        sa.Column("sale_id", sa.Integer(), nullable=False),
        sa.Column("return_date", sa.Date(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, comment="Units returned"),
        sa.Column("reason", sa.String(length=40), nullable=False),
        sa.Column(
            "refund_amount",
            sa.Numeric(precision=12, scale=2, asdecimal=False),
            nullable=False,
            comment="Amount refunded to the customer",
        ),
        sa.CheckConstraint(
            "reason IN ('Defective', 'Wrong Item', 'Changed Mind', 'Damaged in Transit', 'Not as Described')",
            name=op.f("ck_returns_reason_valid"),
        ),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_returns_quantity_positive")),
        sa.CheckConstraint("refund_amount >= 0", name=op.f("ck_returns_refund_non_negative")),
        sa.ForeignKeyConstraint(
            ["sale_id"], ["sales.sale_id"], name=op.f("fk_returns_sale_id_sales")
        ),
        sa.PrimaryKeyConstraint("return_id", name=op.f("pk_returns")),
    )
    with op.batch_alter_table("returns", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_returns_sale_id"), ["sale_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("returns", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_returns_sale_id"))

    op.drop_table("returns")
    with op.batch_alter_table("sales", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_sales_product_id"))
        batch_op.drop_index(batch_op.f("ix_sales_order_id"))

    op.drop_table("sales")
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_orders_order_date"))
        batch_op.drop_index(batch_op.f("ix_orders_employee_id"))
        batch_op.drop_index(batch_op.f("ix_orders_customer_id"))

    op.drop_table("orders")
    with op.batch_alter_table("inventory", schema=None) as batch_op:
        batch_op.drop_index("ix_inventory_region_id")

    op.drop_table("inventory")
    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_products_category_id"))

    op.drop_table("products")
    with op.batch_alter_table("employees", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_employees_region_id"))
        batch_op.drop_index(batch_op.f("ix_employees_manager_id"))

    op.drop_table("employees")
    with op.batch_alter_table("customers", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_customers_region_id"))

    op.drop_table("customers")
    op.drop_table("regions")
    op.drop_table("categories")
