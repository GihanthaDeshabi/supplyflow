"""Business rules for the catalogue and for stock.

Every stock change locks the affected rows, computes the new level, writes a movement and
commits, all in one transaction. Reservation calls are idempotent because the caller retries.
"""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from supplyflow_common.audit import record
from supplyflow_common.auth import Principal
from supplyflow_common.cache import Cache
from supplyflow_common.errors import ConflictError, NotFoundError, UnprocessableError

from . import repositories as repo
from .models import (
    AuditLog,
    Category,
    Inventory,
    Movement,
    MovementType,
    Product,
    Reservation,
    ReservationItem,
    ReservationStatus,
)
from .schemas import AdjustmentIn, ProductCreate, ProductUpdate, ReservationActionIn, ReservationIn
from .stock import InsufficientStock, Level

CATALOG = "catalog"  # cache namespace


async def get_product(session: AsyncSession, product_id: UUID) -> Product:
    product = await session.get(Product, product_id)
    if not product:
        raise NotFoundError("Product not found.")
    return product


async def _require_category(session: AsyncSession, category_id: UUID) -> None:
    if not await session.get(Category, category_id):
        raise UnprocessableError("That category does not exist.", code="unknown_category")


async def create_product(
    session: AsyncSession, cache: Cache, data: ProductCreate, actor: Principal
) -> Product:
    await _require_category(session, data.category_id)
    product = Product(**data.model_dump(exclude={"opening_stock", "reorder_level"}))
    product.stock = Inventory(
        available_quantity=data.opening_stock, reserved_quantity=0, reorder_level=data.reorder_level
    )
    session.add(product)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise ConflictError(f"SKU {data.sku} is already in use.", code="sku_taken") from exc
    if data.opening_stock:
        session.add(
            Movement(
                product_id=product.id,
                movement_type=MovementType.RECEIPT.value,
                available_delta=data.opening_stock,
                reserved_delta=0,
                available_after=data.opening_stock,
                reserved_after=0,
                reason="Opening stock",
                actor_name=actor.name,
            )
        )
    record(
        session, AuditLog, actor, "product.created", "product", product.id,
        f"Added product {product.name} ({product.sku})",
    )  # fmt: skip
    await session.commit()
    await cache.invalidate(CATALOG)
    await session.refresh(product)
    return product


async def update_product(
    session: AsyncSession, cache: Cache, product_id: UUID, data: ProductUpdate, actor: Principal
) -> Product:
    product = await get_product(session, product_id)
    changes = data.model_dump(exclude_unset=True)
    if "category_id" in changes:
        await _require_category(session, changes["category_id"])
    diff = {}
    for field, value in changes.items():
        old = getattr(product, field)
        if old != value:
            diff[field] = [str(old), str(value)]
            setattr(product, field, value)
    if diff:
        off = diff.get("is_active", [None, None])[1] == "False"
        action, verb = ("product.deactivated", "Deactivated") if off else ("product.updated", "Updated")
        record(
            session, AuditLog, actor, action, "product", product.id,
            f"{verb} product {product.name} ({product.sku})", {"changes": diff},
        )  # fmt: skip
        await session.commit()
        await cache.invalidate(CATALOG)
        await session.refresh(product)
    return product


def _apply(
    session: AsyncSession,
    item: Inventory,
    level: Level,
    movement: MovementType,
    reason: str,
    actor_name: str,
    *,
    order_id: UUID | None = None,
    order_reference: str | None = None,
) -> None:
    session.add(
        Movement(
            product_id=item.product_id,
            movement_type=movement.value,
            available_delta=level.available - item.available_quantity,
            reserved_delta=level.reserved - item.reserved_quantity,
            available_after=level.available,
            reserved_after=level.reserved,
            reason=reason,
            order_id=order_id,
            order_reference=order_reference,
            actor_name=actor_name,
        )
    )
    item.available_quantity = level.available
    item.reserved_quantity = level.reserved


def _level(item: Inventory) -> Level:
    return Level(item.available_quantity, item.reserved_quantity)


async def adjust_stock(session: AsyncSession, data: AdjustmentIn, actor: Principal) -> dict:
    item = (await repo.lock_stock(session, [data.product_id])).get(data.product_id)
    if not item:
        raise NotFoundError("Product not found.")
    try:
        level = _level(item).adjust(data.quantity)
    except InsufficientStock as exc:
        raise ConflictError(
            f"Only {item.available_quantity} units are available to remove.",
            code="insufficient_stock",
        ) from exc
    _apply(session, item, level, MovementType(data.kind.value), data.reason, actor.name)
    await session.flush()
    stock = await repo.get_stock(session, data.product_id)
    record(
        session, AuditLog, actor, "inventory.adjusted", "product", data.product_id,
        f"{data.quantity:+d} {stock['name']} ({stock['sku']})",
        {"kind": data.kind.value, "quantity": data.quantity, "reason": data.reason},
    )  # fmt: skip
    await session.commit()
    return stock


async def set_reorder_level(
    session: AsyncSession, product_id: UUID, reorder_level: int, actor: Principal
) -> dict:
    item = (await repo.lock_stock(session, [product_id])).get(product_id)
    if not item:
        raise NotFoundError("Product not found.")
    previous, item.reorder_level = item.reorder_level, reorder_level
    await session.flush()
    stock = await repo.get_stock(session, product_id)
    record(
        session, AuditLog, actor, "inventory.reorder_level", "product", product_id,
        f"Reorder level for {stock['name']} set to {reorder_level}",
        {"changes": {"reorder_level": [previous, reorder_level]}},
    )  # fmt: skip
    await session.commit()
    return stock


# --- Reservations (called by the order service) ---


def _replay(existing: Reservation, data: ReservationIn) -> Reservation:
    """The same order reserved before: answer as we did then, without touching stock."""
    if existing.status == ReservationStatus.RELEASED:
        raise ConflictError("This reservation was already released.", code="reservation_released")
    if {i.product_id: i.quantity for i in existing.items} != {i.product_id: i.quantity for i in data.items}:
        raise ConflictError("This order already holds a different reservation.")
    return existing


async def reserve(session: AsyncSession, data: ReservationIn) -> Reservation:
    """All lines are reserved, or none are."""
    if existing := await repo.lock_reservation(session, data.order_id):
        return _replay(existing, data)

    reservation = Reservation(
        order_id=data.order_id,
        order_reference=data.order_reference,
        status=ReservationStatus.ACTIVE.value,
        items=[ReservationItem(**i.model_dump()) for i in data.items],
    )
    session.add(reservation)
    try:
        # The unique order_id settles a race between two identical requests: one wins here.
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        if existing := await repo.lock_reservation(session, data.order_id):
            return _replay(existing, data)
        raise UnprocessableError("An ordered product does not exist.", code="unknown_product") from exc

    stock = await repo.lock_stock(session, [i.product_id for i in data.items])
    shortages = [
        {
            "product_id": line.product_id,
            "requested": line.quantity,
            "available": stock[line.product_id].available_quantity,
        }
        for line in data.items
        if line.product_id in stock and stock[line.product_id].available_quantity < line.quantity
    ]
    if shortages:
        raise ConflictError(
            "There is not enough stock for this order.", code="insufficient_stock", details=shortages
        )
    for line in data.items:
        item = stock[line.product_id]
        _apply(
            session, item, _level(item).reserve(line.quantity), MovementType.RESERVATION,
            "Reserved for order", data.actor_name,
            order_id=data.order_id, order_reference=data.order_reference,
        )  # fmt: skip
    await session.commit()
    return reservation


async def _finish(
    session: AsyncSession, reservation: Reservation, status: ReservationStatus, actor_name: str
) -> Reservation:
    stock = await repo.lock_stock(session, [i.product_id for i in reservation.items])
    release = status is ReservationStatus.RELEASED
    for line in reservation.items:
        item = stock[line.product_id]
        level = _level(item)
        _apply(
            session, item,
            level.release(line.quantity) if release else level.commit(line.quantity),
            MovementType.RELEASE if release else MovementType.SHIPMENT,
            "Order cancelled" if release else "Order shipped", actor_name,
            order_id=reservation.order_id, order_reference=reservation.order_reference,
        )  # fmt: skip
    reservation.status = status.value
    await session.commit()
    return reservation


async def release(session: AsyncSession, order_id: UUID, data: ReservationActionIn) -> Reservation:
    reservation = await repo.lock_reservation(session, order_id)
    if reservation is None:
        # The order service gave up on a reserve call that may still be on its way to us. Leave a
        # "released" marker so that the late request is refused instead of holding stock forever.
        reservation = Reservation(
            order_id=order_id,
            order_reference=data.order_reference,
            status=ReservationStatus.RELEASED.value,
            items=[],
        )
        session.add(reservation)
        try:
            await session.commit()
            return reservation
        except IntegrityError:
            await session.rollback()
            reservation = await repo.lock_reservation(session, order_id)
    if reservation.status == ReservationStatus.RELEASED:
        return reservation  # repeated request: nothing left to do
    if reservation.status == ReservationStatus.COMMITTED:
        raise ConflictError("This order has already shipped.", code="reservation_committed")
    return await _finish(session, reservation, ReservationStatus.RELEASED, data.actor_name)


async def commit(session: AsyncSession, order_id: UUID, data: ReservationActionIn) -> Reservation:
    reservation = await repo.lock_reservation(session, order_id)
    if reservation is None:
        raise NotFoundError("No reservation exists for this order.")
    if reservation.status == ReservationStatus.COMMITTED:
        return reservation
    if reservation.status == ReservationStatus.RELEASED:
        raise ConflictError("This reservation was released.", code="reservation_released")
    return await _finish(session, reservation, ReservationStatus.COMMITTED, data.actor_name)
