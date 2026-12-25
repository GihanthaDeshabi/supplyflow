from enum import StrEnum
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from supplyflow_common.audit import AuditLogMixin
from supplyflow_common.db import Base, Timestamps, UUIDPrimaryKey


class CustomerType(StrEnum):
    RESTAURANT = "restaurant"
    HOTEL = "hotel"
    SUPERMARKET = "supermarket"
    CAFE = "cafe"
    OTHER = "other"


class User(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('admin', 'sales', 'warehouse')", name="role_valid"),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(default=True)


class Customer(UUIDPrimaryKey, Timestamps, Base):
    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint(
            "customer_type IN ('restaurant', 'hotel', 'supermarket', 'cafe', 'other')",
            name="type_valid",
        ),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        Index("ix_customers_company_name", "company_name"),
    )

    # Human-friendly reference shown in the UI (CUS-0001); the UUID stays the real key.
    number: Mapped[int] = mapped_column(Identity(start=1), unique=True)
    company_name: Mapped[str] = mapped_column(String(160))
    contact_person: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    phone: Mapped[str] = mapped_column(String(30))
    customer_type: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(default=True)

    addresses: Mapped[list["CustomerAddress"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan", lazy="selectin"
    )

    def address(self, kind: str) -> "CustomerAddress | None":
        return next((a for a in self.addresses if a.kind == kind), None)

    @property
    def billing_address(self):
        return self.address("billing")

    @property
    def delivery_address(self):
        return self.address("delivery")


class CustomerAddress(UUIDPrimaryKey, Base):
    __tablename__ = "customer_addresses"
    __table_args__ = (
        CheckConstraint("kind IN ('billing', 'delivery')", name="kind_valid"),
        # Also serves lookups by customer_id, so no separate index is needed.
        UniqueConstraint("customer_id", "kind"),
    )

    customer_id: Mapped[UUID] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(10))
    line1: Mapped[str] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(100))
    postal_code: Mapped[str] = mapped_column(String(20))

    customer: Mapped[Customer] = relationship(back_populates="addresses")


class AuditLog(AuditLogMixin, Base):
    pass
