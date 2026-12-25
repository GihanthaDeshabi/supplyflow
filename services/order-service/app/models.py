from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    Sequence,
    String,
    UniqueConstraint,
    func,
    select,
    text,
)
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from supplyflow_common.audit import AuditLogMixin
from supplyflow_common.db import Base, Timestamps, UUIDPrimaryKey

order_number_seq = Sequence("order_number_seq", start=10001, metadata=Base.metadata)


class OrderItem(UUIDPrimaryKey, Base):
    """SKU, name and price are snapshots: later catalogue edits must not rewrite old orders."""

    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price >= 0", name="price_not_negative"),
        CheckConstraint("line_total = round(unit_price * quantity, 2)", name="line_total_correct"),
        UniqueConstraint("order_id", "product_id"),  # also the index for loading an order's items
    )

    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    product_id: Mapped[UUID]  # owned by the inventory service, so no foreign key
    sku: Mapped[str] = mapped_column(String(32))
    product_name: Mapped[str] = mapped_column(String(160))
    unit: Mapped[str] = mapped_column(String(30))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    quantity: Mapped[int]
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2))


class Order(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'confirmed', 'processing', 'shipped', 'delivered', 'cancelled')",
            name="status_valid",
        ),
        CheckConstraint("payment_status IN ('unpaid', 'paid', 'refunded')", name="payment_valid"),
        CheckConstraint("total = subtotal + tax", name="total_correct"),
        Index("ix_orders_created_at", "created_at"),
        Index("ix_orders_status_created", "status", "created_at"),
        Index("ix_orders_customer_created", "customer_id", "created_at"),
    )

    order_number: Mapped[str] = mapped_column(String(40), unique=True)
    customer_id: Mapped[UUID]  # owned by the identity service, so no foreign key
    customer_name: Mapped[str] = mapped_column(String(160))
    delivery_address: Mapped[str] = mapped_column(String(400))
    status: Mapped[str] = mapped_column(String(12), default="pending")
    payment_status: Mapped[str] = mapped_column(String(10), default="unpaid")
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    tax: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    notes: Mapped[str] = mapped_column(String(500), default="")
    created_by: Mapped[UUID]
    created_by_name: Mapped[str] = mapped_column(String(120))

    items: Mapped[list[OrderItem]] = relationship(
        cascade="all, delete-orphan", order_by=OrderItem.product_name
    )
    history: Mapped[list["StatusChange"]] = relationship(
        cascade="all, delete-orphan", order_by="StatusChange.created_at"
    )
    stock_tasks: Mapped[list["StockTask"]] = relationship(cascade="all, delete-orphan")

    item_count: Mapped[int] = column_property(
        select(func.count(OrderItem.id)).where(OrderItem.order_id == text("orders.id")).scalar_subquery()
    )

    @property
    def stock_synced(self) -> bool:
        """False while the inventory service has not yet confirmed a release or shipment."""
        return all(t.completed_at for t in self.stock_tasks)


class StatusChange(UUIDPrimaryKey, Base):
    __tablename__ = "order_status_changes"
    __table_args__ = (Index("ix_order_status_changes_order_id", "order_id"),)

    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    from_status: Mapped[str | None] = mapped_column(String(12))
    to_status: Mapped[str] = mapped_column(String(12))
    note: Mapped[str] = mapped_column(String(300), default="")
    actor_name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class OrderAttempt(UUIDPrimaryKey, Timestamps, Base):
    """Durable state of the create-order workflow, committed BEFORE inventory is called.

    started -> completed                    the normal path
    started -> rejected                     inventory said no; nothing was reserved
    started -> compensating -> compensated  the outcome is unknown or saving failed: undo it
    """

    __tablename__ = "order_attempts"
    __table_args__ = (
        CheckConstraint(
            "state IN ('started', 'completed', 'rejected', 'compensating', 'compensated')",
            name="state_valid",
        ),
        UniqueConstraint("created_by", "idempotency_key"),
        # Partial index: the recovery worker only ever looks for unfinished attempts.
        Index(
            "ix_order_attempts_unfinished",
            "updated_at",
            postgresql_where=text("state IN ('started', 'compensating')"),
        ),
    )

    idempotency_key: Mapped[str] = mapped_column(String(80))
    fingerprint: Mapped[str] = mapped_column(String(64))
    order_id: Mapped[UUID] = mapped_column(unique=True)
    order_number: Mapped[str] = mapped_column(String(40))
    state: Mapped[str] = mapped_column(String(14), default="started")
    created_by: Mapped[UUID]
    last_error: Mapped[str] = mapped_column(String(300), default="")


class StockTask(UUIDPrimaryKey, Base):
    """Transactional outbox: a promise to tell inventory about a cancellation or shipment.
    Written together with the status change, delivered right after, retried until it succeeds."""

    __tablename__ = "stock_tasks"
    __table_args__ = (
        CheckConstraint("action IN ('release', 'commit')", name="action_valid"),
        UniqueConstraint("order_id", "action"),
        Index("ix_stock_tasks_pending", "created_at", postgresql_where=text("completed_at IS NULL")),
    )

    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    order_number: Mapped[str] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(String(10))
    actor_name: Mapped[str] = mapped_column(String(120))
    attempts: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None]


class AuditLog(AuditLogMixin, Base):
    pass
