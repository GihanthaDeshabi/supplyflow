from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from supplyflow_common.app import get_cache
from supplyflow_common.auth import Principal, Role, current_principal, require_roles
from supplyflow_common.cache import Cache
from supplyflow_common.pagination import Page, PageParams, page_params

from .. import repositories, services
from ..database import Session
from ..schemas import CategoryOut, ProductCreate, ProductOut, ProductUpdate

router = APIRouter(prefix="/api/v1", tags=["Products"])
AnyUser = Annotated[Principal, Depends(current_principal)]
Admin = Annotated[Principal, Depends(require_roles(Role.ADMIN))]
CacheDep = Annotated[Cache, Depends(get_cache)]


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(session: Session, _: AnyUser):
    return await repositories.list_categories(session)


@router.get("/products", response_model=Page[ProductOut])
async def list_products(
    request: Request,
    session: Session,
    cache: CacheDep,
    _: AnyUser,
    page: Annotated[PageParams, Depends(page_params)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    category_id: UUID | None = None,
    is_active: bool | None = None,
    sort: Literal["name", "sku", "unit_price", "created_at"] = "name",
    order: Literal["asc", "desc"] = "asc",
):
    """Cached. Contains catalogue data only; stock is served uncached by /inventory."""
    filters = {
        "search": search,
        "category_id": category_id,
        "is_active": is_active,
        "sort": sort,
        "descending": order == "desc",
    }

    async def load():
        items, meta = await repositories.list_products(session, page, **filters)
        return {"items": [ProductOut.model_validate(i) for i in items], "meta": meta}

    ttl = request.app.state.settings.catalog_cache_seconds
    return await cache.get_or_set(services.CATALOG, {**filters, "page": page}, ttl, load)


@router.post("/products", response_model=ProductOut, status_code=201)
async def create_product(body: ProductCreate, session: Session, cache: CacheDep, actor: Admin):
    return await services.create_product(session, cache, body, actor)


@router.get("/products/{product_id}", response_model=ProductOut)
async def get_product(product_id: UUID, session: Session, _: AnyUser):
    return await services.get_product(session, product_id)


@router.patch("/products/{product_id}", response_model=ProductOut)
async def update_product(
    product_id: UUID, body: ProductUpdate, session: Session, cache: CacheDep, actor: Admin
):
    return await services.update_product(session, cache, product_id, body, actor)
