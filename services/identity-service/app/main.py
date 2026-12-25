from fastapi import FastAPI

from supplyflow_common.app import create_service_app, get_session
from supplyflow_common.audit import audit_router
from supplyflow_common.auth import Principal
from supplyflow_common.errors import UnauthorizedError

from .api import auth, customers, users
from .config import Settings
from .models import AuditLog, User
from .services import to_principal


async def startup(app: FastAPI) -> None:
    async def verify(principal: Principal) -> Principal:
        async with app.state.sessionmaker() as session:
            user = await session.get(User, principal.id)
        if not user or not user.is_active:
            raise UnauthorizedError("This account is no longer active.")
        return to_principal(user)  # the current role, not the one in an older token

    app.state.verify_principal = verify


app = create_service_app(
    Settings(),
    title="SupplyFlow Identity & Customers",
    description="Sign-in, users, roles and the customer directory.",
    on_startup=startup,
)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(customers.router)
app.include_router(customers.internal_router)
app.include_router(audit_router(AuditLog, get_session, "identity"))
