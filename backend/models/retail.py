"""ORM models for the retail sales database.

Column ``comment`` values double as business definitions: the schema-retrieval
step (Phase 4) reads them from ``Base.metadata`` so the LLM sees each metric's
meaning even on databases that do not store comments (SQLite).

Money columns use ``asdecimal=False``: analytics queries run as raw SQL, and
plain floats avoid Decimal/SQLite mismatches. Values are rounded to 2 decimals
when written.
"""

from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.base import Base

Money = Numeric(12, 2, asdecimal=False)
Rate = Numeric(4, 2, asdecimal=False)


class Region(Base):
    """A sales region."""

    __tablename__ = "regions"

    region_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    country: Mapped[str] = mapped_column(String(60))

    customers: Mapped[list["Customer"]] = relationship(back_populates="region")
    employees: Mapped[list["Employee"]] = relationship(back_populates="region")
    inventory_items: Mapped[list["Inventory"]] = relationship(back_populates="region")


class Category(Base):
    """A top-level product category."""

    __tablename__ = "categories"

    category_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    description: Mapped[str] = mapped_column(String(200))

    products: Mapped[list["Product"]] = relationship(back_populates="category")


class Employee(Base):
    """A sales employee. Regional managers have no manager; representatives report to one."""

    __tablename__ = "employees"
    __table_args__ = (
        CheckConstraint(
            "role IN ('Sales Representative', 'Regional Sales Manager')", name="role_valid"
        ),
    )

    employee_id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(50))
    last_name: Mapped[str] = mapped_column(String(50))
    email: Mapped[str] = mapped_column(String(120), unique=True)
    role: Mapped[str] = mapped_column(String(40))
    region_id: Mapped[int] = mapped_column(ForeignKey("regions.region_id"), index=True)
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("employees.employee_id"), index=True)
    hire_date: Mapped[date] = mapped_column(Date)

    region: Mapped[Region] = relationship(back_populates="employees")
    orders: Mapped[list["Order"]] = relationship(back_populates="employee")


class Customer(Base):
    """A customer. Their region is the region of every order they place."""

    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint(
            "segment IN ('Consumer', 'Corporate', 'Small Business')", name="segment_valid"
        ),
    )

    customer_id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(50))
    last_name: Mapped[str] = mapped_column(String(50))
    email: Mapped[str] = mapped_column(String(120), unique=True)
    segment: Mapped[str] = mapped_column(
        String(20), comment="Consumer, Corporate or Small Business"
    )
    region_id: Mapped[int] = mapped_column(ForeignKey("regions.region_id"), index=True)
    city: Mapped[str] = mapped_column(String(80))
    state: Mapped[str] = mapped_column(String(50))
    signup_date: Mapped[date] = mapped_column(Date)

    region: Mapped[Region] = relationship(back_populates="customers")
    orders: Mapped[list["Order"]] = relationship(back_populates="customer")


class Product(Base):
    """A product in the catalog."""

    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("unit_price > 0", name="unit_price_positive"),
        CheckConstraint("unit_cost > 0", name="unit_cost_positive"),
    )

    product_id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.category_id"), index=True)
    sub_category: Mapped[str] = mapped_column(String(60))
    unit_price: Mapped[float] = mapped_column(Money, comment="List price per unit")
    unit_cost: Mapped[float] = mapped_column(Money, comment="Cost to the business per unit")
    is_active: Mapped[bool] = mapped_column(default=True)

    category: Mapped[Category] = relationship(back_populates="products")
    sales: Mapped[list["Sale"]] = relationship(back_populates="product")
    inventory_items: Mapped[list["Inventory"]] = relationship(back_populates="product")


class Order(Base):
    """An order header. Line items are in ``sales``."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "ship_mode IN ('Standard', 'Second Class', 'Express', 'Same Day')",
            name="ship_mode_valid",
        ),
        CheckConstraint("ship_date >= order_date", name="ship_after_order"),
    )

    order_id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.customer_id"), index=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.employee_id"), index=True, comment="Sales representative"
    )
    order_date: Mapped[date] = mapped_column(Date, index=True)
    ship_date: Mapped[date] = mapped_column(Date)
    ship_mode: Mapped[str] = mapped_column(String(20))

    customer: Mapped[Customer] = relationship(back_populates="orders")
    employee: Mapped[Employee] = relationship(back_populates="orders")
    sales: Mapped[list["Sale"]] = relationship(back_populates="order")


class Sale(Base):
    """An order line item (the fact table). Revenue, cost and profit are stored per line."""

    __tablename__ = "sales"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price > 0", name="unit_price_positive"),
        CheckConstraint("discount >= 0 AND discount <= 0.8", name="discount_range"),
        CheckConstraint("revenue >= 0", name="revenue_non_negative"),
        CheckConstraint("cost >= 0", name="cost_non_negative"),
    )

    sale_id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.order_id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.product_id"), index=True)
    quantity: Mapped[int]
    unit_price: Mapped[float] = mapped_column(Money, comment="List price per unit at time of sale")
    discount: Mapped[float] = mapped_column(Rate, comment="Discount fraction, 0.10 means 10% off")
    revenue: Mapped[float] = mapped_column(
        Money, comment="Net revenue = quantity * unit_price * (1 - discount)"
    )
    cost: Mapped[float] = mapped_column(Money, comment="Total cost = quantity * product unit_cost")
    profit: Mapped[float] = mapped_column(Money, comment="Profit = revenue - cost")

    order: Mapped[Order] = relationship(back_populates="sales")
    product: Mapped[Product] = relationship(back_populates="sales")
    returns: Mapped[list["ProductReturn"]] = relationship(back_populates="sale")


class ProductReturn(Base):
    """A customer return of (part of) a sale line. Returns do not alter ``sales`` rows."""

    __tablename__ = "returns"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("refund_amount >= 0", name="refund_non_negative"),
        CheckConstraint(
            "reason IN ('Defective', 'Wrong Item', 'Changed Mind', "
            "'Damaged in Transit', 'Not as Described')",
            name="reason_valid",
        ),
    )

    return_id: Mapped[int] = mapped_column(primary_key=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sales.sale_id"), index=True)
    return_date: Mapped[date] = mapped_column(Date)
    quantity: Mapped[int] = mapped_column(comment="Units returned")
    reason: Mapped[str] = mapped_column(String(40))
    refund_amount: Mapped[float] = mapped_column(Money, comment="Amount refunded to the customer")

    sale: Mapped[Sale] = relationship(back_populates="returns")


class Inventory(Base):
    """Stock of a product held by a regional warehouse."""

    __tablename__ = "inventory"
    __table_args__ = (
        UniqueConstraint("product_id", "region_id", name="uq_inventory_product_id_region_id"),
        CheckConstraint("quantity_on_hand >= 0", name="quantity_non_negative"),
        CheckConstraint("reorder_level >= 0", name="reorder_level_non_negative"),
        Index("ix_inventory_region_id", "region_id"),
    )

    inventory_id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.product_id"))
    region_id: Mapped[int] = mapped_column(ForeignKey("regions.region_id"))
    quantity_on_hand: Mapped[int]
    reorder_level: Mapped[int] = mapped_column(comment="Restock when quantity_on_hand falls below")
    last_restocked_date: Mapped[date] = mapped_column(Date)

    product: Mapped[Product] = relationship(back_populates="inventory_items")
    region: Mapped[Region] = relationship(back_populates="inventory_items")
