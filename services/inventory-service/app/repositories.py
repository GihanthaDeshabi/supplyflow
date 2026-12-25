"""All SQL for this service."""

from collections.abc import Iterable
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import Date, Select, and_, case, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager

from supplyflow_common.pagination import PageMeta, PageParams, like, paginate

from .models import Category, Inventory, Movement, Product, Reservation
from .schemas import StockState
from .stock import stock_state

PRODUCT_SORTS = {
    "name": Product.name,
    "sku": Product.sku,
    "unit_price": Product.unit_price,
    "created_at": Product.created_at,
}
STOCK_SORTS = {
    "name": Product.name,
    "available": Inventory.available_quantity,
    # How close to the reorder point: the most urgent rows sort first.
    "urgency": Inventory.available_quantity - Inventory.reorder_level,
}
LOW = and_(Inventory.available_quantity > 0, Inventory.available_quantity <= Inventory.reorder_level)
OUT = Inventory.available_quantity == 0


def _search(stmt: Select, search: str | None, category_id: UUID | None) -> Select:
    if search and search.strip():
        stmt = stmt.where(or_(Product.name.ilike(like(search)), Product.sku.ilike(like(search))))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    return stmt


async def list_categories(session: AsyncSession) -> list[Category]:
    return list(await session.scalars(select(Category).order_by(Category.name)))


async def list_products(
    session: AsyncSession,
    page: PageParams,
    *,
    search: str | None,
    category_id: UUID | None,
    is_active: bool | None,
    sort: str,
    descending: bool,
) -> tuple[list[Product], PageMeta]:
    stmt = _search(select(Product), search, category_id)
    if is_active is not None:
        stmt = stmt.where(Product.is_active.is_(is_active))
    column = PRODUCT_SORTS[sort]
    stmt = stmt.order_by(column.desc() if descending else column.asc(), Product.id)
    return await paginate(session, stmt, page)


def stock_row(item: Inventory) -> dict:
    p = item.product
    return {
        "product_id": p.id,
        "sku": p.sku,
        "name": p.name,
        "unit": p.unit,
        "unit_price": p.unit_price,
        "is_active": p.is_active,
        "category": {"id": p.category.id, "name": p.category.name, "slug": p.category.slug},
        "available_quantity": item.available_quantity,
        "reserved_quantity": item.reserved_quantity,
        "on_hand_quantity": item.available_quantity + item.reserved_quantity,
        "reorder_level": item.reorder_level,
        "state": stock_state(item.available_quantity, item.reorder_level),
        "updated_at": item.updated_at,
    }


def _stock_query() -> Select:
    # One query with joins. Loading product and category lazily per row would be N+1 queries.
    return (
        select(Inventory)
        .join(Inventory.product)
        .join(Product.category)
        .options(contains_eager(Inventory.product).contains_eager(Product.category))
    )


async def list_stock(
    session: AsyncSession,
    page: PageParams,
    *,
    search: str | None = None,
    category_id: UUID | None = None,
    state: StockState | None = None,
    active_only: bool = False,
    low_or_out: bool = False,
    sort: str = "name",
    descending: bool = False,
) -> tuple[list[dict], PageMeta]:
    stmt = _search(_stock_query(), search, category_id)
    if active_only:
        stmt = stmt.where(Product.is_active.is_(True))
    if low_or_out:
        stmt = stmt.where(or_(LOW, OUT))
    if state is StockState.LOW:
        stmt = stmt.where(LOW)
    elif state is StockState.OUT:
        stmt = stmt.where(OUT)
    elif state is StockState.OK:
        stmt = stmt.where(~LOW, ~OUT)
    column = STOCK_SORTS[sort]
    stmt = stmt.order_by(column.desc() if descending else column.asc(), Inventory.product_id)
    items, meta = await paginate(session, stmt, page)
    return [stock_row(i) for i in items], meta


async def get_stock(session: AsyncSession, product_id: UUID) -> dict | None:
    stmt = _stock_query().where(Inventory.product_id == product_id).execution_options(populate_existing=True)
    item = await session.scalar(stmt)
    return stock_row(item) if item else None


async def stock_stats(session: AsyncSession) -> dict:
    stmt = (
        select(
            func.count().label("products"),
            func.count().filter(LOW).label("low"),
            func.count().filter(OUT).label("out"),
            func.coalesce(func.sum(Inventory.available_quantity), 0).label("units_available"),
            func.coalesce(func.sum(Inventory.reserved_quantity), 0).label("units_reserved"),
            func.coalesce(
                func.sum((Inventory.available_quantity + Inventory.reserved_quantity) * Product.unit_price),
                0,
            ).label("stock_value"),
        )
        .select_from(Inventory)
        .join(Product)
        .where(Product.is_active.is_(True))
    )
    return dict((await session.execute(stmt)).one()._mapping)


async def lock_stock(session: AsyncSession, product_ids: Iterable[UUID]) -> dict[UUID, Inventory]:
    """SELECT ... FOR UPDATE. Always locking in ID order means two orders that share products
    queue behind each other instead of deadlocking."""
    stmt = (
        select(Inventory)
        .where(Inventory.product_id.in_(list(product_ids)))
        .order_by(Inventory.product_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return {i.product_id: i for i in await session.scalars(stmt)}


async def lock_reservation(session: AsyncSession, order_id: UUID) -> Reservation | None:
    return await session.scalar(
        select(Reservation)
        .where(Reservation.order_id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def products_by_ids(session: AsyncSession, ids: list[UUID]) -> list[Product]:
    return list(await session.scalars(select(Product).where(Product.id.in_(ids))))


async def list_movements(
    session: AsyncSession,
    page: PageParams,
    *,
    product_id: UUID | None,
    order_id: UUID | None,
    movement_type: str | None,
    search: str | None,
) -> tuple[list[dict], PageMeta]:
    stmt = (
        select(Movement)
        .join(Movement.product)
        .join(Product.category)
        .options(contains_eager(Movement.product).contains_eager(Product.category))
        .order_by(Movement.created_at.desc(), Movement.id)
    )
    if product_id:
        stmt = stmt.where(Movement.product_id == product_id)
    if order_id:
        stmt = stmt.where(Movement.order_id == order_id)
    if movement_type:
        stmt = stmt.where(Movement.movement_type == movement_type)
    if search and search.strip():
        term = like(search)
        stmt = stmt.where(
            or_(Product.name.ilike(term), Product.sku.ilike(term), Movement.order_reference.ilike(term))
        )
    items, meta = await paginate(session, stmt, page)
    fields = (
        "id", "product_id", "movement_type", "available_delta", "reserved_delta", "available_after",
        "reserved_after", "reason", "order_id", "order_reference", "actor_name", "created_at",
    )  # fmt: skip
    rows = [
        {f: getattr(m, f) for f in fields} | {"sku": m.product.sku, "product_name": m.product.name}
        for m in items
    ]
    return rows, meta


async def movement_summary(session: AsyncSession, start: date, end: date) -> list[dict]:
    day = cast(func.timezone("UTC", Movement.created_at), Date)

    def total(kind: str, column):
        return func.coalesce(func.sum(case((Movement.movement_type == kind, column), else_=0)), 0)

    stmt = (
        select(
            day.label("day"),
            total("receipt", Movement.available_delta).label("received"),
            total("adjustment", Movement.available_delta).label("adjusted"),
            total("shipment", -Movement.reserved_delta).label("shipped"),
        )
        .where(Movement.created_at >= start, Movement.created_at < end + timedelta(days=1))
        .group_by(day)
        .order_by(day)
    )
    found = {r.day: dict(r._mapping) for r in await session.execute(stmt)}
    # Days without movements count too: callers add up consecutive days into weeks.
    days = (start + timedelta(days=n) for n in range((end - start).days + 1))
    return [found.get(d, {"day": d, "received": 0, "adjusted": 0, "shipped": 0}) for d in days]
