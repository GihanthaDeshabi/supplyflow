from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from supplyflow_common.app import get_cache
from supplyflow_common.auth import Principal, Role, current_principal, require_roles
from supplyflow_common.cache import Cache
from supplyflow_common.pagination import Page, PageParams, page_params

from .. import repositories
from ..database import Session
from ..domain import OrderStatus, PaymentStatus
from ..schemas import CancelIn, OrderCreate, OrderOut, OrderSummary, PaymentIn, StatusIn
from ..services import OrderService

router = APIRouter(prefix="/api/v1/orders", tags=["Orders"])
AnyUser = Annotated[Principal, Depends(current_principal)]
SalesUser = Annotated[Principal, Depends(require_roles(Role.ADMIN, Role.SALES))]


def order_service(
    request: Request, session: Session, cache: Annotated[Cache, Depends(get_cache)]
) -> OrderService:
    state = request.app.state
    return OrderService(session, cache, state.settings, state.identity, state.inventory)


Service = Annotated[OrderService, Depends(order_service)]


@router.get("", response_model=Page[OrderSummary])
async def list_orders(
    session: Session,
    _: AnyUser,
    page: Annotated[PageParams, Depends(page_params)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    status: OrderStatus | None = None,
    payment_status: PaymentStatus | None = None,
    customer_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    sort: Literal["created_at", "total", "order_number", "customer_name"] = "created_at",
    order: Literal["asc", "desc"] = "desc",
):
    items, meta = await repositories.list_orders(
        session,
        page,
        search=search,
        status=status,
        payment_status=payment_status,
        customer_id=customer_id,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
        descending=order == "desc",
    )
    return {"items": items, "meta": meta}


@router.post("", response_model=OrderOut, status_code=201)
async def create_order(
    body: OrderCreate,
    response: Response,
    service: Service,
    actor: SalesUser,
    idempotency_key: Annotated[str, Header(min_length=8, max_length=80, pattern=r"^[\w-]+$")],
):
    """201 for a new order; 200 when the key repeats an order that already exists."""
    order, created = await service.create(body, idempotency_key, actor)
    if not created:
        response.status_code = 200
    return order


@router.get("/{order_id}", response_model=OrderOut)
async def get_order(order_id: UUID, service: Service, _: AnyUser):
    return await service.get(order_id)


@router.patch("/{order_id}/status", response_model=OrderOut)
async def change_status(order_id: UUID, body: StatusIn, service: Service, actor: AnyUser):
    """Who may set which status is decided per target status in domain.py."""
    return await service.change_status(order_id, body.status, actor)


@router.post("/{order_id}/cancel", response_model=OrderOut)
async def cancel_order(order_id: UUID, body: CancelIn, service: Service, actor: SalesUser):
    return await service.cancel(order_id, body.reason, actor)


@router.patch("/{order_id}/payment", response_model=OrderOut)
async def set_payment(order_id: UUID, body: PaymentIn, service: Service, actor: SalesUser):
    """Record keeping only. No money moves."""
    return await service.set_payment(order_id, body.payment_status, actor)
