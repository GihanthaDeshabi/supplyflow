"""All SQL for this service, including the reporting aggregations."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from supplyflow_common.pagination import PageMeta, PageParams, like, paginate

from .domain import OrderStatus
from .models import Order, OrderAttempt, OrderItem, StockTask, order_number_seq

ORDER_SORTS = {
    "created_at": Order.created_at,
    "total": Order.total,
    "order_number": Order.order_number,
    "customer_name": Order.customer_name,
}
# What counts as revenue: every order that was neither cancelled nor refunded.
IS_REVENUE = (Order.status != "cancelled", Order.payment_status != "refunded")


async def next_order_number(session: AsyncSession) -> str:
    return f"SF-{await session.scalar(order_number_seq)}"


async def get_order(session: AsyncSession, order_id: UUID, *, lock: bool = False) -> Order | None:
    # selectinload fetches each collection with one IN query rather than one query per row.
    stmt = (
        select(Order)
        .where(Order.id == order_id)
        .options(selectinload(Order.items), selectinload(Order.history), selectinload(Order.stock_tasks))
        .execution_options(populate_existing=True)
    )
    return await session.scalar(stmt.with_for_update() if lock else stmt)


async def list_orders(
    session: AsyncSession,
    page: PageParams,
    *,
    search: str | None,
    status: OrderStatus | None,
    payment_status: str | None,
    customer_id: UUID | None,
    date_from: date | None,
    date_to: date | None,
    sort: str,
    descending: bool,
) -> tuple[list[Order], PageMeta]:
    stmt = select(Order)
    if search and search.strip():
        term = like(search)
        stmt = stmt.where(or_(Order.order_number.ilike(term), Order.customer_name.ilike(term)))
    if status:
        stmt = stmt.where(Order.status == status.value)
    if payment_status:
        stmt = stmt.where(Order.payment_status == payment_status)
    if customer_id:
        stmt = stmt.where(Order.customer_id == customer_id)
    if date_from:
        stmt = stmt.where(Order.created_at >= date_from)
    if date_to:
        stmt = stmt.where(Order.created_at < date_to + timedelta(days=1))
    column = ORDER_SORTS[sort]
    stmt = stmt.order_by(column.desc() if descending else column.asc(), Order.id)
    return await paginate(session, stmt, page)


async def get_attempt(session: AsyncSession, user_id: UUID, key: str) -> OrderAttempt | None:
    return await session.scalar(
        select(OrderAttempt)
        .where(OrderAttempt.created_by == user_id, OrderAttempt.idempotency_key == key)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def lock_attempt(session: AsyncSession, attempt_id: UUID) -> OrderAttempt:
    return await session.scalar(
        select(OrderAttempt)
        .where(OrderAttempt.id == attempt_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def unfinished_attempts(session: AsyncSession, stale_before: datetime) -> list[OrderAttempt]:
    """SKIP LOCKED lets several instances of this service share the work without colliding."""
    stmt = (
        select(OrderAttempt)
        .where(
            OrderAttempt.state.in_(["started", "compensating"]),
            OrderAttempt.updated_at < stale_before,
        )
        .order_by(OrderAttempt.updated_at)
        .limit(20)
        .with_for_update(skip_locked=True)
    )
    return list(await session.scalars(stmt))


async def pending_stock_tasks(session: AsyncSession) -> list[StockTask]:
    # Fewest attempts first, so one permanently failing task cannot starve the others.
    stmt = (
        select(StockTask)
        .where(StockTask.completed_at.is_(None))
        .order_by(StockTask.attempts, StockTask.created_at)
        .limit(20)
    )
    return list(await session.scalars(stmt))


# --- Reports: PostgreSQL aggregates; only the finished numbers travel to the browser ---


def _between(start: date, end: date):
    return Order.created_at >= start, Order.created_at < end + timedelta(days=1)


async def orders_by_status(session: AsyncSession, start: date, end: date) -> list[dict]:
    stmt = (
        select(Order.status, func.count().label("orders")).where(*_between(start, end)).group_by(Order.status)
    )
    counts = {row.status: row.orders for row in await session.execute(stmt)}
    return [{"status": s.value, "orders": counts.get(s.value, 0)} for s in OrderStatus]


async def _revenue(session: AsyncSession, start: date, end: date) -> tuple[Decimal, int]:
    stmt = select(func.coalesce(func.sum(Order.total), 0), func.count()).where(
        *_between(start, end), *IS_REVENUE
    )
    return tuple((await session.execute(stmt)).one())


async def sales_totals(session: AsyncSession, start: date, end: date) -> dict:
    span = end - start + timedelta(days=1)
    revenue, orders = await _revenue(session, start, end)
    previous_revenue, previous_orders = await _revenue(session, start - span, end - span)
    return {
        "revenue": revenue,
        "orders": orders,
        "average_order": round(Decimal(revenue) / orders, 2) if orders else Decimal("0.00"),
        "previous_revenue": previous_revenue,
        "previous_orders": previous_orders,
    }


async def revenue_by_date(session: AsyncSession, start: date, end: date) -> list[dict]:
    # generate_series yields a row for days without sales, so charts show real gaps as zero.
    stmt = text(
        """
        SELECT d::date AS day,
               COALESCE(SUM(o.total), 0) AS revenue,
               COUNT(o.id) AS orders
        FROM generate_series(CAST(:start AS timestamp), CAST(:end AS timestamp),
                             interval '1 day') AS d
        LEFT JOIN orders o
               ON o.created_at >= d AT TIME ZONE 'UTC'
              AND o.created_at < (d + interval '1 day') AT TIME ZONE 'UTC'
              AND o.status <> 'cancelled'
              AND o.payment_status <> 'refunded'
        GROUP BY d
        ORDER BY d
        """
    )
    params = {
        "start": datetime.combine(start, datetime.min.time()),
        "end": datetime.combine(end, datetime.min.time()),
    }
    return [dict(r._mapping) for r in await session.execute(stmt, params)]


async def top_products(session: AsyncSession, start: date, end: date, limit: int) -> list[dict]:
    revenue = func.sum(OrderItem.line_total)
    stmt = (
        select(
            OrderItem.product_id,
            func.max(OrderItem.sku).label("sku"),
            func.max(OrderItem.product_name).label("product_name"),
            func.sum(OrderItem.quantity).label("units"),
            revenue.label("revenue"),
        )
        .join(Order, Order.id == OrderItem.order_id)
        .where(*_between(start, end), *IS_REVENUE)
        .group_by(OrderItem.product_id)
        .order_by(revenue.desc(), OrderItem.product_id)
        .limit(limit)
    )
    return [dict(r._mapping) for r in await session.execute(stmt)]


async def revenue_by_customer(session: AsyncSession, start: date, end: date, limit: int) -> list[dict]:
    revenue = func.sum(Order.total)
    stmt = (
        select(
            Order.customer_id,
            func.max(Order.customer_name).label("customer_name"),
            func.count().label("orders"),
            revenue.label("revenue"),
        )
        .where(*_between(start, end), *IS_REVENUE)
        .group_by(Order.customer_id)
        .order_by(revenue.desc(), Order.customer_id)
        .limit(limit)
    )
    return [dict(r._mapping) for r in await session.execute(stmt)]
