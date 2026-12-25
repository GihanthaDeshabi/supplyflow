"""Shared list envelope: {"items": [...], "meta": {page, page_size, total, total_pages}}."""

from math import ceil
from typing import Annotated, Any

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession


class PageMeta(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class Page[T](BaseModel):
    items: list[T]
    meta: PageMeta


class PageParams(BaseModel):
    page: int = 1
    page_size: int = 20

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def page_params(
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PageParams:
    return PageParams(page=page, page_size=page_size)


async def paginate(
    session: AsyncSession, stmt: Select, params: PageParams, *, scalars: bool = True
) -> tuple[list[Any], PageMeta]:
    total = await session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    result = await session.execute(stmt.limit(params.page_size).offset(params.offset))
    rows = list(result.scalars().unique()) if scalars else list(result.all())
    meta = PageMeta(
        page=params.page,
        page_size=params.page_size,
        total=total,
        total_pages=ceil(total / params.page_size),
    )
    return rows, meta


def like(term: str) -> str:
    """Escape LIKE wildcards so a search for '50%' means the literal text."""
    escaped = term.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
