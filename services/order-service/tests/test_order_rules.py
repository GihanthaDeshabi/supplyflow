from decimal import Decimal

import pytest

from app.domain import (
    OrderStatus,
    can_transition,
    line_total,
    may_set_status,
    order_totals,
    request_fingerprint,
)
from supplyflow_common.auth import Role


def test_totals_use_exact_decimals_and_round_half_up():
    assert line_total(Decimal("0.10"), 3) == Decimal("0.30")  # 0.30000000000000004 with floats
    assert order_totals([Decimal("10.00"), Decimal("0.05")], Decimal("0.10")) == (
        Decimal("10.05"),
        Decimal("1.01"),  # 1.005 rounds up
        Decimal("11.06"),
    )


ALLOWED = {
    ("pending", "confirmed"), ("pending", "cancelled"), ("confirmed", "processing"),
    ("confirmed", "cancelled"), ("processing", "shipped"), ("processing", "cancelled"),
    ("shipped", "delivered"),
}  # fmt: skip


@pytest.mark.parametrize("current", list(OrderStatus))
@pytest.mark.parametrize("target", list(OrderStatus))
def test_every_status_pair(current, target):
    assert can_transition(current, target) is ((current.value, target.value) in ALLOWED)


def test_who_may_set_which_status():
    assert may_set_status(Role.SALES, OrderStatus.CONFIRMED)
    assert not may_set_status(Role.SALES, OrderStatus.SHIPPED)
    assert may_set_status(Role.WAREHOUSE, OrderStatus.SHIPPED)
    assert not may_set_status(Role.WAREHOUSE, OrderStatus.CANCELLED)
    assert all(may_set_status(Role.ADMIN, s) for s in OrderStatus if s is not OrderStatus.PENDING)


def test_fingerprint_ignores_key_order_but_not_values():
    assert request_fingerprint({"a": 1, "b": 2}) == request_fingerprint({"b": 2, "a": 1})
    assert request_fingerprint({"a": 1}) != request_fingerprint({"a": 2})
