from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from supplyflow_common.auth import Principal, Role, require_roles
from supplyflow_common.pagination import Page, PageParams, page_params

from .. import repositories, services
from ..database import Session
from ..schemas import UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/api/v1/users", tags=["Users"])
Admin = Annotated[Principal, Depends(require_roles(Role.ADMIN))]


@router.get("", response_model=Page[UserOut])
async def list_users(session: Session, _: Admin, page: Annotated[PageParams, Depends(page_params)]):
    items, meta = await repositories.list_users(session, page)
    return {"items": items, "meta": meta}


@router.post("", response_model=UserOut, status_code=201)
async def create_user(body: UserCreate, session: Session, actor: Admin):
    return await services.create_user(session, body, actor)


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(user_id: UUID, body: UserUpdate, session: Session, actor: Admin):
    return await services.update_user(session, user_id, body, actor)
