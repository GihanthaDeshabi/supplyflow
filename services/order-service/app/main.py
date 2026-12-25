import asyncio
import contextlib

from fastapi import FastAPI

from supplyflow_common.app import create_service_app, get_session
from supplyflow_common.audit import audit_router
from supplyflow_common.http import ServiceClient

from . import recovery
from .api import orders, reports
from .clients import IdentityClient, InventoryClient
from .config import Settings
from .models import AuditLog


async def startup(app: FastAPI) -> None:
    s: Settings = app.state.settings
    options = {"timeout": s.upstream_timeout_seconds}
    app.state.identity = IdentityClient(
        ServiceClient("identity", s.identity_service_url, s.internal_api_token, **options)
    )
    app.state.inventory = InventoryClient(
        ServiceClient("inventory", s.inventory_service_url, s.internal_api_token, **options)
    )
    app.state.recovery = None
    if s.recovery_interval_seconds > 0:
        app.state.recovery = asyncio.create_task(recovery.run_forever(app))


async def shutdown(app: FastAPI) -> None:
    if app.state.recovery:
        app.state.recovery.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await app.state.recovery
    await app.state.identity.http.close()
    await app.state.inventory.http.close()


app = create_service_app(
    Settings(),
    title="SupplyFlow Orders",
    description="Order lifecycle, the create-order workflow and sales reports.",
    on_startup=startup,
    on_shutdown=shutdown,
)
app.include_router(orders.router)
app.include_router(reports.router)
app.include_router(audit_router(AuditLog, get_session, "orders"))
