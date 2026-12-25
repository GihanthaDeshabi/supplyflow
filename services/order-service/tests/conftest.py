from pathlib import Path

import httpx
import pytest

from app.main import app
from supplyflow_common.auth import Role
from supplyflow_common.testing import bearer, prepare_database, truncate_all


@pytest.fixture(scope="session")
async def running_app():
    prepare_database(Path(__file__).resolve().parent.parent)
    async with app.router.lifespan_context(app):
        yield app


@pytest.fixture
async def client(running_app):
    await truncate_all(running_app.state.sessionmaker)
    running_app.state.cache.client._data.clear()
    transport = httpx.ASGITransport(app=running_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def as_admin(running_app):
    return bearer(running_app.state.settings, Role.ADMIN)


@pytest.fixture
def as_sales(running_app):
    return bearer(running_app.state.settings, Role.SALES)


@pytest.fixture
def as_warehouse(running_app):
    return bearer(running_app.state.settings, Role.WAREHOUSE)


@pytest.fixture
def internal(running_app):
    return {"x-internal-token": running_app.state.settings.internal_api_token}
