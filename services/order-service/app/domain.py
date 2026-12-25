"""Order rules as pure functions: no database, no HTTP."""

import hashlib
import json
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from supplyflow_common.auth import Role

CENT = Decimal("0.01")


class OrderStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class PaymentStatus(StrEnum):
    UNPAID = "unpaid"
    PAID = "paid"
    REFUNDED = "refunded"


S = OrderStatus
TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    S.PENDING: frozenset({S.CONFIRMED, S.CANCELLED}),
    S.CONFIRMED: frozenset({S.PROCESSING, S.CANCELLED}),
    S.PROCESSING: frozenset({S.SHIPPED, S.CANCELLED}),
    S.SHIPPED: frozenset({S.DELIVERED}),
    S.DELIVERED: frozenset(),
    S.CANCELLED: frozenset(),
}

# Sales owns the agreement with the customer; the warehouse owns the physical goods.
SALES = frozenset({Role.ADMIN, Role.SALES})
WAREHOUSE = frozenset({Role.ADMIN, Role.WAREHOUSE})
WHO_MAY_SET: dict[OrderStatus, frozenset[Role]] = {
    S.CONFIRMED: SALES,
    S.CANCELLED: SALES,
    S.PROCESSING: WAREHOUSE,
    S.SHIPPED: WAREHOUSE,
    S.DELIVERED: WAREHOUSE,
}

PAYMENT_TRANSITIONS: dict[PaymentStatus, frozenset[PaymentStatus]] = {
    PaymentStatus.UNPAID: frozenset({PaymentStatus.PAID}),
    PaymentStatus.PAID: frozenset({PaymentStatus.REFUNDED}),
    PaymentStatus.REFUNDED: frozenset(),
}


def can_transition(current: OrderStatus, target: OrderStatus) -> bool:
    return target in TRANSITIONS[current]


def may_set_status(role: Role, target: OrderStatus) -> bool:
    return role in WHO_MAY_SET.get(target, frozenset())


def line_total(unit_price: Decimal, quantity: int) -> Decimal:
    return (unit_price * quantity).quantize(CENT, ROUND_HALF_UP)


def order_totals(line_totals: Iterable[Decimal], tax_rate: Decimal) -> tuple[Decimal, Decimal, Decimal]:
    """Returns (subtotal, tax, total). Tax is rounded once, on the subtotal."""
    subtotal = sum(line_totals, Decimal("0.00"))
    tax = (subtotal * tax_rate).quantize(CENT, ROUND_HALF_UP)
    return subtotal, tax, subtotal + tax


def request_fingerprint(payload: dict) -> str:
    """Detects an idempotency key that is reused for a different order."""
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
