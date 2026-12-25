from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from .models import MovementType, ReservationStatus

MAX_QUANTITY = 1_000_000


def _text(max_length: int, min_length: int = 1):
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length),
    ]


Sku = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{2,31}$"),
    AfterValidator(str.upper),
]
Price = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
Quantity = Annotated[int, Field(ge=0, le=MAX_QUANTITY)]


class StockState(StrEnum):
    OK = "ok"
    LOW = "low"
    OUT = "out"


class Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CategoryOut(Orm):
    id: UUID
    name: str
    slug: str


class ProductOut(Orm):
    id: UUID
    sku: str
    name: str
    description: str
    category: CategoryOut
    unit_price: Decimal
    unit: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProductCreate(BaseModel):
    sku: Sku
    name: _text(160, 2)
    description: Annotated[str, Field(max_length=2000)] = ""
    category_id: UUID
    unit_price: Price
    unit: _text(30)
    opening_stock: Quantity = 0
    reorder_level: Quantity = 0


class ProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: _text(160, 2) | None = None
    description: Annotated[str, Field(max_length=2000)] | None = None
    category_id: UUID | None = None
    unit_price: Price | None = None
    unit: _text(30) | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _no_nulls(self):
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class StockOut(BaseModel):
    product_id: UUID
    sku: str
    name: str
    unit: str
    unit_price: Decimal
    is_active: bool
    category: CategoryOut
    available_quantity: int
    reserved_quantity: int
    on_hand_quantity: int
    reorder_level: int
    state: StockState
    updated_at: datetime


class StockStats(BaseModel):
    products: int
    low: int
    out: int
    units_available: int
    units_reserved: int
    stock_value: Decimal


class AdjustmentKind(StrEnum):
    RECEIPT = "receipt"  # goods in: adds stock
    ADJUSTMENT = "adjustment"  # correction, damage or count: adds or removes


class AdjustmentIn(BaseModel):
    product_id: UUID
    kind: AdjustmentKind
    quantity: Annotated[int, Field(ge=-MAX_QUANTITY, le=MAX_QUANTITY)]
    reason: _text(200, 3)

    @model_validator(mode="after")
    def _direction(self):
        if self.quantity == 0:
            raise ValueError("quantity cannot be zero")
        if self.kind is AdjustmentKind.RECEIPT and self.quantity < 0:
            raise ValueError("a receipt must add stock")
        return self


class ReorderLevelIn(BaseModel):
    reorder_level: Quantity


class MovementOut(BaseModel):
    id: UUID
    product_id: UUID
    sku: str
    product_name: str
    movement_type: MovementType
    available_delta: int
    reserved_delta: int
    available_after: int
    reserved_after: int
    reason: str
    order_id: UUID | None
    order_reference: str | None
    actor_name: str
    created_at: datetime


class MovementSummaryRow(BaseModel):
    day: date
    received: int
    adjusted: int
    shipped: int


# --- internal (service-to-service) ---


class LookupIn(BaseModel):
    product_ids: Annotated[list[UUID], Field(min_length=1, max_length=100)]


class ReservationLine(BaseModel):
    product_id: UUID
    quantity: Annotated[int, Field(gt=0, le=MAX_QUANTITY)]


class ReservationIn(BaseModel):
    order_id: UUID
    order_reference: _text(40)
    actor_name: _text(120)
    items: Annotated[list[ReservationLine], Field(min_length=1, max_length=100)]

    @model_validator(mode="after")
    def _unique_products(self):
        if len({i.product_id for i in self.items}) != len(self.items):
            raise ValueError("each product may appear only once")
        return self


class ReservationActionIn(BaseModel):
    order_reference: _text(40)
    actor_name: _text(120)


class ReservationLineOut(Orm):
    product_id: UUID
    quantity: int


class ReservationOut(Orm):
    order_id: UUID
    order_reference: str
    status: ReservationStatus
    items: list[ReservationLineOut]
