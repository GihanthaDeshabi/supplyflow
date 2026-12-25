from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from supplyflow_common.auth import Principal, Role, require_internal, require_roles
from supplyflow_common.pagination import Page, PageParams, page_params

from .. import repositories, services
from ..database import Session
from ..models import CustomerType
from ..schemas import CustomerCreate, CustomerOut, CustomerStats, CustomerUpdate

router = APIRouter(prefix="/api/v1/customers", tags=["Customers"])
internal_router = APIRouter(
    prefix="/internal/v1/customers", tags=["Internal"], dependencies=[Depends(require_internal)]
)
SalesUser = Annotated[Principal, Depends(require_roles(Role.ADMIN, Role.SALES))]


@router.get("", response_model=Page[CustomerOut])
async def list_customers(
    session: Session,
    _: SalesUser,
    page: Annotated[PageParams, Depends(page_params)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    customer_type: CustomerType | None = None,
    is_active: bool | None = None,
    sort: Literal["company_name", "created_at", "number"] = "company_name",
    order: Literal["asc", "desc"] = "asc",
):
    items, meta = await repositories.list_customers(
        session,
        page,
        search=search,
        customer_type=customer_type,
        is_active=is_active,
        sort=sort,
        descending=order == "desc",
    )
    return {"items": items, "meta": meta}


@router.get("/stats", response_model=CustomerStats)
async def stats(session: Session, _: SalesUser):
    return await repositories.customer_stats(session)


@router.post("", response_model=CustomerOut, status_code=201)
async def create_customer(body: CustomerCreate, session: Session, actor: SalesUser):
    return await services.create_customer(session, body, actor)


@router.get("/{customer_id}", response_model=CustomerOut)
async def get_customer(customer_id: UUID, session: Session, _: SalesUser):
    return await services.get_customer(session, customer_id)


@router.patch("/{customer_id}", response_model=CustomerOut)
async def update_customer(customer_id: UUID, body: CustomerUpdate, session: Session, actor: SalesUser):
    return await services.update_customer(session, customer_id, body, actor)


@internal_router.get("/{customer_id}", response_model=CustomerOut)
async def get_customer_internal(customer_id: UUID, session: Session):
    return await services.get_customer(session, customer_id)
