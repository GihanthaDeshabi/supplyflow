from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import OAuth2PasswordRequestForm

from supplyflow_common.app import get_cache
from supplyflow_common.auth import COOKIE_NAME, Principal, create_access_token, current_principal
from supplyflow_common.cache import Cache

from .. import services
from ..database import Session
from ..models import User
from ..schemas import LoginIn, TokenOut, UserOut

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])
CacheDep = Annotated[Cache, Depends(get_cache)]


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/login", response_model=UserOut)
async def login(body: LoginIn, request: Request, response: Response, session: Session, cache: CacheDep):
    """Browser sign-in. The token goes into an HttpOnly cookie and is never visible to scripts."""
    settings = request.app.state.settings
    user = await services.authenticate(
        session, cache, settings, body.email, body.password, _client_ip(request)
    )
    minutes = settings.access_token_minutes
    response.set_cookie(
        COOKIE_NAME,
        create_access_token(services.to_principal(user), settings, minutes),
        max_age=minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return user


@router.post("/token", response_model=TokenOut)
async def token(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    request: Request,
    session: Session,
    cache: CacheDep,
):
    """Sign-in for scripts and Swagger: returns a Bearer token. `username` is the email."""
    settings = request.app.state.settings
    user = await services.authenticate(
        session, cache, settings, form.username.lower(), form.password, _client_ip(request)
    )
    access = create_access_token(services.to_principal(user), settings, settings.access_token_minutes)
    return TokenOut(access_token=access)


@router.post("/logout", status_code=204)
async def logout(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/me", response_model=UserOut)
async def me(session: Session, principal: Annotated[Principal, Depends(current_principal)]):
    return await session.get(User, principal.id)
