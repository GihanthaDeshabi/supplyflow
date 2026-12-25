from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .domain import OrderStatus, PaymentStatus


class Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class OrderLineIn(BaseModel):
    product_id: UUID
    quantity: Annotated[int, Field(gt=0, le=100_000)]


class OrderCreate(BaseModel):
    """No prices here on purpose: the server never trusts amounts from a client."""

    model_config = ConfigDict(extra="forbid")

    customer_id: UUID
    items: Annotated[list[OrderLineIn], Field(min_length=1, max_length=50)]
    delivery_address: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=400)] | None
    ) = None
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""

    @model_validator(mode="after")
    def _unique_products(self):
        if len({i.product_id for i in self.items}) != len(self.items):
            raise ValueError("each product may appear only once")
        return self


class StatusIn(BaseModel):
    status: OrderStatus


class CancelIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class PaymentIn(BaseModel):
    payment_status: PaymentStatus


class OrderItemOut(Orm):
    product_id: UUID
    sku: str
    product_name: str
    unit: str
    unit_price: Decimal
    quantity: int
    line_total: Decimal


class StatusChangeOut(Orm):
    from_status: OrderStatus | None
    to_status: OrderStatus
    note: str
    actor_name: str
    created_at: datetime


class OrderSummary(Orm):
    id: UUID
    order_number: str
    customer_id: UUID
    customer_name: str
    status: OrderStatus
    payment_status: PaymentStatus
    total: Decimal
    item_count: int
    created_by_name: str
    created_at: datetime
    updated_at: datetime


class OrderOut(OrderSummary):
    delivery_address: str
    subtotal: Decimal
    tax: Decimal
    notes: str
    items: list[OrderItemOut]
    history: list[StatusChangeOut]
    stock_synced: bool


class StatusCount(BaseModel):
    status: OrderStatus
    orders: int


class RevenuePoint(BaseModel):
    day: date
    revenue: Decimal
    orders: int


class ProductSales(BaseModel):
    product_id: UUID
    sku: str
    product_name: str
    units: int
    revenue: Decimal


class CustomerSales(BaseModel):
    customer_id: UUID
    customer_name: str
    orders: int
    revenue: Decimal


class SalesTotals(BaseModel):
    revenue: Decimal
    orders: int
    average_order: Decimal
    previous_revenue: Decimal
    previous_orders: int


class SalesReport(BaseModel):
    date_from: date
    date_to: date
    totals: SalesTotals
    revenue_by_date: list[RevenuePoint]
    orders_by_status: list[StatusCount]
    top_products: list[ProductSales]
    revenue_by_customer: list[CustomerSales]
