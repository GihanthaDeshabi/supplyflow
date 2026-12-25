"""JWT validation and role checks used by every service.

Browsers authenticate with an HttpOnly cookie; API clients may send a Bearer token instead.
Cookies are attached automatically by browsers, so state-changing cookie requests must also
carry a custom header. A cross-site form cannot set one, and CORS blocks scripts from trying.
"""

import hmac
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from uuid import UUID

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from .config import CommonSettings
from .errors import ForbiddenError, UnauthorizedError

COOKIE_NAME = "supplyflow_session"
CSRF_HEADER = "x-supplyflow-client"
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_bearer = HTTPBearer(auto_error=False, description="Token from POST /api/v1/auth/token")


class Role(StrEnum):
    ADMIN = "admin"
    SALES = "sales"
    WAREHOUSE = "warehouse"


class Principal(BaseModel):
    """Who is calling, as stated by a verified token."""

    id: UUID
    email: str
    name: str
    role: Role


def create_access_token(user: Principal, settings: CommonSettings, minutes: int) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user.id),
        "email": user.email,
        "name": user.name,
        "role": user.role.value,
        "iss": settings.jwt_issuer,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, settings: CommonSettings) -> Principal:
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],  # pinned: never trust the token's own header
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
        return Principal(id=claims["sub"], email=claims["email"], name=claims["name"], role=claims["role"])
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Your session has expired. Sign in again.", code="token_expired") from exc
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise UnauthorizedError("Your session is not valid. Sign in again.") from exc


async def _confirm(request: Request, principal: Principal) -> Principal:
    """The identity service owns the users table, so it re-checks the account on every request.
    The other services trust the token until it expires."""
    verify = getattr(request.app.state, "verify_principal", None)
    return await verify(principal) if verify else principal


async def current_principal(
    request: Request, bearer: HTTPAuthorizationCredentials | None = Depends(_bearer)
) -> Principal:
    settings: CommonSettings = request.app.state.settings
    if bearer:
        return await _confirm(request, decode_access_token(bearer.credentials, settings))
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise UnauthorizedError("Sign in to continue.")
    if request.method not in _SAFE_METHODS and CSRF_HEADER not in request.headers:
        raise ForbiddenError("Missing client header.", code="csrf_header_missing")
    return await _confirm(request, decode_access_token(token, settings))


def require_roles(*roles: Role):
    """Dependency factory: `user: Principal = Depends(require_roles(Role.ADMIN))`."""

    async def _check(user: Principal = Depends(current_principal)) -> Principal:
        if user.role not in roles:
            raise ForbiddenError("Your role does not allow this action.")
        return user

    return _check


async def require_internal(request: Request) -> None:
    """Guards /internal routes. The gateway never forwards them; this is the second lock."""
    settings: CommonSettings = request.app.state.settings
    supplied = request.headers.get("x-internal-token", "")
    if not hmac.compare_digest(supplied.encode(), settings.internal_api_token.encode()):
        raise UnauthorizedError("Internal endpoint.")
