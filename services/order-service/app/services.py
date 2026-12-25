"""Order workflows.

One database transaction cannot span two services. Creating an order is therefore a small saga:

  1. commit an OrderAttempt ("started")   so that a crash leaves evidence
  2. ask inventory to reserve stock       idempotent, keyed by order ID
  3. commit the order + "completed"       one local transaction
  on failure: release the reservation     now, or later through recovery.py

No database connection is held during HTTP calls: each step commits first, which returns the
connection to the pool.
"""

import logging
from uuid import UUID, uuid4

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from supplyflow_common.audit import record
from supplyflow_common.auth import Principal
from supplyflow_common.cache import Cache
from supplyflow_common.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    UnprocessableError,
)

from . import domain
from . import repositories as repo
from .clients import IdentityClient, InventoryClient
from .config import Settings
from .domain import OrderStatus, PaymentStatus
from .models import AuditLog, Order, OrderAttempt, OrderItem, StatusChange, StockTask
from .schemas import OrderCreate

logger = logging.getLogger(__name__)
REPORTS = "reports"  # cache namespace


class OrderService:
    def __init__(
        self,
        session: AsyncSession,
        cache: Cache,
        settings: Settings,
        identity: IdentityClient,
        inventory: InventoryClient,
    ) -> None:
        self.session = session
        self.cache = cache
        self.settings = settings
        self.identity = identity
        self.inventory = inventory

    async def get(self, order_id: UUID, *, lock: bool = False) -> Order:
        order = await repo.get_order(self.session, order_id, lock=lock)
        if not order:
            raise NotFoundError("Order not found.")
        return order

    # --- create ---

    async def create(self, data: OrderCreate, key: str, actor: Principal) -> tuple[Order, bool]:
        """Returns (order, created). A repeated key returns the first order, created=False."""
        fingerprint = domain.request_fingerprint(data.model_dump(mode="json"))
        if replay := await self._replay(actor, key, fingerprint):
            return replay, False

        customer = await self.identity.get_customer(data.customer_id)
        if not customer["is_active"]:
            raise UnprocessableError("This customer is inactive.", code="inactive_customer")
        order = await self._price(data, customer, actor)

        attempt_id = await self._start_attempt(order, key, fingerprint, actor)
        try:
            await self.inventory.reserve(
                order.id,
                order.order_number,
                actor.name,
                [{"product_id": str(i.product_id), "quantity": i.quantity} for i in order.items],
            )
        except ConflictError as exc:
            await self._set_attempt(attempt_id, "rejected", exc.message)
            raise
        except BaseException as exc:
            # Timeout, 5xx or client disconnect: stock may or may not be reserved. Undo to be sure.
            await self._compensate(attempt_id, repr(exc))
            raise

        try:
            await self._save(order, attempt_id, actor)
        except AppError:
            raise
        except BaseException as exc:
            await self._compensate(attempt_id, repr(exc))
            raise
        await self.cache.invalidate(REPORTS)
        return await self.get(order.id), True

    async def _replay(self, actor: Principal, key: str, fingerprint: str) -> Order | None:
        attempt = await repo.get_attempt(self.session, actor.id, key)
        order_id = attempt.order_id if attempt else None
        state = attempt.state if attempt else None
        same = attempt is None or attempt.fingerprint == fingerprint
        await self.session.rollback()  # drop the row lock before any HTTP call
        if not same:
            raise UnprocessableError(
                "This idempotency key was used for a different order.", code="idempotency_mismatch"
            )
        if state == "completed":
            return await self.get(order_id)
        if state in ("started", "compensating"):
            raise ConflictError(
                "This order is still being processed. Try again in a minute.", code="order_in_progress"
            )
        return None  # new key, or an earlier attempt that ended without an order

    async def _price(self, data: OrderCreate, customer: dict, actor: Principal) -> Order:
        products = await self.inventory.lookup([i.product_id for i in data.items])
        items = []
        for line in data.items:
            product = products.get(line.product_id)
            if not product or not product["is_active"]:
                name = product["name"] if product else "A product"
                raise UnprocessableError(f"{name} is not available for sale.", code="unavailable_product")
            price = domain.Decimal(product["unit_price"])
            items.append(
                OrderItem(
                    product_id=line.product_id,
                    sku=product["sku"],
                    product_name=product["name"],
                    unit=product["unit"],
                    unit_price=price,
                    quantity=line.quantity,
                    line_total=domain.line_total(price, line.quantity),
                )
            )
        subtotal, tax, total = domain.order_totals((i.line_total for i in items), self.settings.tax_rate)
        address = customer["delivery_address"] or {}
        default = ", ".join(filter(None, (address.get(k) for k in ("line1", "city", "postal_code"))))
        if not (data.delivery_address or default):
            raise UnprocessableError("This customer has no delivery address.", code="no_address")
        return Order(
            id=uuid4(),
            customer_id=data.customer_id,
            customer_name=customer["company_name"],
            delivery_address=data.delivery_address or default,
            status=OrderStatus.PENDING.value,
            payment_status=PaymentStatus.UNPAID.value,
            subtotal=subtotal,
            tax=tax,
            total=total,
            notes=data.notes,
            created_by=actor.id,
            created_by_name=actor.name,
            items=items,
        )

    async def _start_attempt(self, order: Order, key: str, fingerprint: str, actor: Principal) -> UUID:
        order.order_number = await repo.next_order_number(self.session)
        attempt = await repo.get_attempt(self.session, actor.id, key)
        if attempt is None:
            attempt = OrderAttempt(idempotency_key=key, created_by=actor.id)
            self.session.add(attempt)
        elif attempt.state not in ("rejected", "compensated"):
            raise ConflictError("This order is already being processed.", code="order_in_progress")
        # A retry gets a NEW order ID: the old one is marked released in the inventory service.
        attempt.fingerprint = fingerprint
        attempt.order_id = order.id
        attempt.order_number = order.order_number
        attempt.state = "started"
        attempt.last_error = ""
        try:
            await self.session.commit()
        except IntegrityError as exc:  # an identical request won the race on the unique key
            await self.session.rollback()
            raise ConflictError("This order is already being processed.", code="order_in_progress") from exc
        return attempt.id

    async def _save(self, order: Order, attempt_id: UUID, actor: Principal) -> None:
        attempt = await repo.lock_attempt(self.session, attempt_id)
        if attempt.state != "started":
            # We were so slow that recovery already gave the stock back.
            raise ServiceUnavailableError("The order took too long and was undone. Try again.")
        attempt.state = "completed"
        order.history = [StatusChange(from_status=None, to_status=order.status, actor_name=actor.name)]
        self.session.add(order)
        await self.session.flush()
        record(
            self.session, AuditLog, actor, "order.created", "order", order.id,
            f"Created order {order.order_number} for {order.customer_name}",
            {"total": str(order.total), "lines": len(order.items)},
        )  # fmt: skip
        await self.session.commit()

    async def _set_attempt(self, attempt_id: UUID, state: str, error: str = "") -> OrderAttempt:
        await self.session.rollback()
        attempt = await repo.lock_attempt(self.session, attempt_id)
        attempt.state = state
        attempt.last_error = error[:300]
        await self.session.commit()
        return attempt

    async def _compensate(self, attempt_id: UUID, error: str) -> None:
        """Best effort now. If inventory is unreachable the attempt stays 'compensating' and the
        recovery worker finishes the job."""
        await self.session.rollback()
        attempt = await repo.lock_attempt(self.session, attempt_id)
        if attempt.state == "completed":
            # The commit succeeded but its confirmation was lost. The order exists: keep its stock.
            await self.session.rollback()
            return
        attempt = await self._set_attempt(attempt_id, "compensating", error)
        logger.warning("compensating order", extra={"fields": {"order_id": attempt.order_id}})
        try:
            await self.inventory.settle(attempt.order_id, "release", attempt.order_number, "System")
        except ServiceUnavailableError:
            return
        await self._set_attempt(attempt_id, "compensated", error)

    # --- lifecycle ---

    async def change_status(self, order_id: UUID, target: OrderStatus, actor: Principal) -> Order:
        if target is OrderStatus.CANCELLED:
            raise UnprocessableError("Use the cancel endpoint and give a reason.", code="use_cancel")
        return await self._transition(order_id, target, actor)

    async def cancel(self, order_id: UUID, reason: str, actor: Principal) -> Order:
        return await self._transition(order_id, OrderStatus.CANCELLED, actor, reason)

    async def _transition(
        self, order_id: UUID, target: OrderStatus, actor: Principal, note: str = ""
    ) -> Order:
        if not domain.may_set_status(actor.role, target):
            raise ForbiddenError(f"Your role cannot mark orders as {target.value}.")
        # The row lock makes a simultaneous "ship" and "cancel" take turns; the second one then
        # sees the new status and is refused.
        order = await self.get(order_id, lock=True)
        current = OrderStatus(order.status)
        if current is target:
            await self.session.rollback()
            return await self.get(order_id)  # repeated request: same answer, no side effects
        if not domain.can_transition(current, target):
            raise ConflictError(
                f"An order that is {current.value} cannot become {target.value}.",
                code="invalid_transition",
            )
        order.status = target.value
        order.history.append(
            StatusChange(from_status=current, to_status=target, note=note, actor_name=actor.name)
        )
        details = {"from": current.value, "to": target.value}
        if note:
            details["reason"] = note
        if target is OrderStatus.CANCELLED and order.payment_status == PaymentStatus.PAID:
            order.payment_status = PaymentStatus.REFUNDED.value
            details["payment"] = "refunded"

        action = {OrderStatus.CANCELLED: "release", OrderStatus.SHIPPED: "commit"}.get(target)
        task = None
        if action:
            task = StockTask(order_number=order.order_number, action=action, actor_name=actor.name)
            order.stock_tasks.append(task)
        cancelled = target is OrderStatus.CANCELLED
        record(
            self.session, AuditLog, actor,
            "order.cancelled" if cancelled else "order.status_changed", "order", order.id,
            f"Order {order.order_number}: {current.value} to {target.value}", details,
        )  # fmt: skip
        await self.session.commit()
        await self.cache.invalidate(REPORTS)
        if task:
            await deliver_stock_task(self.session, self.inventory, task)
        return await self.get(order_id)

    async def set_payment(self, order_id: UUID, target: PaymentStatus, actor: Principal) -> Order:
        order = await self.get(order_id, lock=True)
        current = PaymentStatus(order.payment_status)
        if current is target:
            await self.session.rollback()
            return await self.get(order_id)
        if order.status == OrderStatus.CANCELLED:
            raise ConflictError("Cancelled orders cannot be changed.", code="invalid_transition")
        if target not in domain.PAYMENT_TRANSITIONS[current]:
            raise ConflictError(
                f"A payment that is {current.value} cannot become {target.value}.",
                code="invalid_transition",
            )
        order.payment_status = target.value
        record(
            self.session, AuditLog, actor, "order.payment_changed", "order", order.id,
            f"Order {order.order_number} marked {target.value}",
            {"from": current.value, "to": target.value},
        )  # fmt: skip
        await self.session.commit()
        await self.cache.invalidate(REPORTS)
        return await self.get(order_id)


async def deliver_stock_task(session: AsyncSession, inventory: InventoryClient, task: StockTask) -> bool:
    try:
        await inventory.settle(task.order_id, task.action, task.order_number, task.actor_name)
    except ServiceUnavailableError as exc:
        task.attempts += 1
        task.last_error = exc.message[:300]
        await session.commit()
        return False
    task.completed_at = func.now()
    task.last_error = ""
    await session.commit()
    return True
