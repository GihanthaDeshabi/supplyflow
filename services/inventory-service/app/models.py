from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from supplyflow_common.audit import AuditLogMixin
from supplyflow_common.db import Base, Timestamps, UUIDPrimaryKey


class ReservationStatus(StrEnum):
    ACTIVE = "active"
    RELEASED = "released"
    COMMITTED = "committed"


class MovementType(StrEnum):
    RECEIPT = "receipt"
    ADJUSTMENT = "adjustment"
    RESERVATION = "reservation"
    RELEASE = "release"
    SHIPMENT = "shipment"


class Category(UUIDPrimaryKey, Base):
    __tablename__ = "categories"

    name: Mapped[str] = mapped_column(String(80), unique=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)


class Product(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("unit_price > 0", name="price_positive"),
        CheckConstraint("sku = upper(sku)", name="sku_uppercase"),
        Index("ix_products_name", "name"),
    )

    sku: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    category_id: Mapped[UUID] = mapped_column(ForeignKey("categories.id", ondelete="RESTRICT"), index=True)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    unit: Mapped[str] = mapped_column(String(30))
    is_active: Mapped[bool] = mapped_column(default=True)

    category: Mapped[Category] = relationship(lazy="joined")
    stock: Mapped["Inventory"] = relationship(back_populates="product", cascade="all, delete-orphan")


class Inventory(Base):
    """One row per product. `available` can still be sold; `reserved` is promised to open orders.
    Units physically on the shelf = available + reserved."""

    __tablename__ = "inventory"
    __table_args__ = (
        # The last line of defence: even buggy code cannot commit negative stock.
        CheckConstraint("available_quantity >= 0", name="available_not_negative"),
        CheckConstraint("reserved_quantity >= 0", name="reserved_not_negative"),
        CheckConstraint("reorder_level >= 0", name="reorder_not_negative"),
    )

    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), primary_key=True)
    available_quantity: Mapped[int] = mapped_column(default=0)
    reserved_quantity: Mapped[int] = mapped_column(default=0)
    reorder_level: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    product: Mapped[Product] = relationship(back_populates="stock")


class Reservation(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "reservations"
    __table_args__ = (CheckConstraint("status IN ('active', 'released', 'committed')", name="status_valid"),)

    # The order ID is the idempotency key: one order can hold at most one reservation.
    order_id: Mapped[UUID] = mapped_column(unique=True)
    order_reference: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(12))

    items: Mapped[list["ReservationItem"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class ReservationItem(Base):
    __tablename__ = "reservation_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity_positive"),)

    reservation_id: Mapped[UUID] = mapped_column(
        ForeignKey("reservations.id", ondelete="CASCADE"), primary_key=True
    )
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), primary_key=True)
    quantity: Mapped[int]


class Movement(UUIDPrimaryKey, Base):
    """Append-only stock ledger. Summing the deltas of a product gives its current stock."""

    __tablename__ = "inventory_movements"
    __table_args__ = (
        CheckConstraint(
            "movement_type IN ('receipt', 'adjustment', 'reservation', 'release', 'shipment')",
            name="type_valid",
        ),
        CheckConstraint("available_delta <> 0 OR reserved_delta <> 0", name="not_empty"),
        Index("ix_inventory_movements_product_created", "product_id", "created_at"),
        Index("ix_inventory_movements_created_at", "created_at"),
    )

    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"))
    movement_type: Mapped[str] = mapped_column(String(12))
    available_delta: Mapped[int]
    reserved_delta: Mapped[int]
    available_after: Mapped[int]
    reserved_after: Mapped[int]
    reason: Mapped[str] = mapped_column(String(200))
    order_id: Mapped[UUID | None]
    order_reference: Mapped[str | None] = mapped_column(String(40))
    actor_name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    product: Mapped[Product] = relationship()


class AuditLog(AuditLogMixin, Base):
    pass
