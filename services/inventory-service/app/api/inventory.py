from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from supplyflow_common.auth import Principal, Role, current_principal, require_roles
from supplyflow_common.errors import NotFoundError, UnprocessableError
from supplyflow_common.pagination import Page, PageParams, page_params

from .. import repositories, services
from ..database import Session
from ..models import MovementType
from ..schemas import (
    AdjustmentIn,
    MovementOut,
    MovementSummaryRow,
    ReorderLevelIn,
    StockOut,
    StockState,
    StockStats,
)

router = APIRouter(prefix="/api/v1/inventory", tags=["Inventory"])
AnyUser = Annotated[Principal, Depends(current_principal)]
StockKeeper = Annotated[Principal, Depends(require_roles(Role.ADMIN, Role.WAREHOUSE))]
Paging = Annotated[PageParams, Depends(page_params)]


@router.get("", response_model=Page[StockOut])
async def list_stock(
    session: Session,
    _: AnyUser,
    page: Paging,
    search: Annotated[str | None, Query(max_length=100)] = None,
    category_id: UUID | None = None,
    state: StockState | None = None,
    active_only: bool = False,
    sort: Literal["name", "available", "urgency"] = "name",
    order: Literal["asc", "desc"] = "asc",
):
    """Never cached: people make promises to customers based on these numbers."""
    items, meta = await repositories.list_stock(
        session,
        page,
        search=search,
        category_id=category_id,
        state=state,
        active_only=active_only,
        sort=sort,
        descending=order == "desc",
    )
    return {"items": items, "meta": meta}


@router.get("/stats", response_model=StockStats)
async def stats(session: Session, _: AnyUser):
    return await repositories.stock_stats(session)


@router.get("/low-stock", response_model=Page[StockOut])
async def low_stock(session: Session, _: AnyUser, page: Paging):
    """Active products at or below their reorder level, most urgent first."""
    items, meta = await repositories.list_stock(
        session, page, active_only=True, low_or_out=True, sort="urgency"
    )
    return {"items": items, "meta": meta}


@router.post("/adjustments", response_model=StockOut, status_code=201)
async def adjust(body: AdjustmentIn, session: Session, actor: StockKeeper):
    return await services.adjust_stock(session, body, actor)


@router.get("/movements", response_model=Page[MovementOut])
async def movements(
    session: Session,
    _: StockKeeper,
    page: Paging,
    product_id: UUID | None = None,
    order_id: UUID | None = None,
    movement_type: MovementType | None = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
):
    items, meta = await repositories.list_movements(
        session,
        page,
        product_id=product_id,
        order_id=order_id,
        movement_type=movement_type,
        search=search,
    )
    return {"items": items, "meta": meta}


@router.get("/movements/summary", response_model=list[MovementSummaryRow])
async def movement_summary(session: Session, _: AnyUser, date_from: date, date_to: date):
    if date_from > date_to or (date_to - date_from).days > 731:
        raise UnprocessableError("Choose a valid date range of two years or less.")
    return await repositories.movement_summary(session, date_from, date_to)


@router.get("/{product_id}", response_model=StockOut)
async def get_stock(product_id: UUID, session: Session, _: AnyUser):
    stock = await repositories.get_stock(session, product_id)
    if not stock:
        raise NotFoundError("Product not found.")
    return stock


@router.patch("/{product_id}", response_model=StockOut)
async def set_reorder_level(product_id: UUID, body: ReorderLevelIn, session: Session, actor: StockKeeper):
    return await services.set_reorder_level(session, product_id, body.reorder_level, actor)
