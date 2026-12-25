"""All SQL for this service. Services above decide *what* to do; this decides *how* to fetch."""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from supplyflow_common.pagination import PageMeta, PageParams, like, paginate

from .models import Customer, User

CUSTOMER_SORTS = {
    "company_name": Customer.company_name,
    "created_at": Customer.created_at,
    "number": Customer.number,
}


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    return await session.scalar(select(User).where(User.email == email.lower()))


async def list_users(session: AsyncSession, page: PageParams) -> tuple[list[User], PageMeta]:
    return await paginate(session, select(User).order_by(User.full_name, User.id), page)


async def active_admin_ids_for_update(session: AsyncSession) -> list[UUID]:
    """Locks the admin rows so two admins cannot demote each other at the same moment."""
    stmt = (
        select(User.id)
        .where(User.role == "admin", User.is_active.is_(True))
        .order_by(User.id)
        .with_for_update()
    )
    return list(await session.scalars(stmt))


async def list_customers(
    session: AsyncSession,
    page: PageParams,
    *,
    search: str | None,
    customer_type: str | None,
    is_active: bool | None,
    sort: str,
    descending: bool,
) -> tuple[list[Customer], PageMeta]:
    stmt = select(Customer)
    if search and search.strip():
        term = like(search)
        stmt = stmt.where(
            or_(
                Customer.company_name.ilike(term),
                Customer.contact_person.ilike(term),
                Customer.email.ilike(term),
            )
        )
    if customer_type:
        stmt = stmt.where(Customer.customer_type == customer_type)
    if is_active is not None:
        stmt = stmt.where(Customer.is_active.is_(is_active))
    column = CUSTOMER_SORTS[sort]
    # The unique ID as tie-breaker keeps page boundaries stable.
    stmt = stmt.order_by(column.desc() if descending else column.asc(), Customer.id)
    return await paginate(session, stmt, page)


async def customer_stats(session: AsyncSession) -> dict[str, int]:
    row = (
        await session.execute(
            select(
                func.count().label("total"),
                func.count().filter(Customer.is_active.is_(True)).label("active"),
            ).select_from(Customer)
        )
    ).one()
    return {"total": row.total, "active": row.active}
