from supplyflow_common.app import create_service_app, get_session
from supplyflow_common.audit import audit_router

from .api import internal, inventory, products
from .config import Settings
from .models import AuditLog

app = create_service_app(
    Settings(),
    title="SupplyFlow Products & Inventory",
    description="The catalogue, stock levels, reservations and the stock ledger.",
)
app.include_router(products.router)
app.include_router(inventory.router)
app.include_router(internal.router)
app.include_router(audit_router(AuditLog, get_session, "inventory"))
