from pathlib import Path

import httpx
import pytest

from app.main import app
from app.models import User
from app.services import to_principal
from supplyflow_common.auth import Role, create_access_token
from supplyflow_common.testing import prepare_database, truncate_all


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


async def signed_in(app, role: Role) -> dict[str, str]:
    """This service checks that the account exists, so the token needs a real user behind it."""
    async with app.state.sessionmaker() as session:
        user = User(email=f"{role}@headers.example", full_name=f"Test {role}", role=role, password_hash="-")
        session.add(user)
        await session.commit()
    token = create_access_token(to_principal(user), app.state.settings, 5)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def as_admin(running_app, client):
    return await signed_in(running_app, Role.ADMIN)


@pytest.fixture
async def as_sales(running_app, client):
    return await signed_in(running_app, Role.SALES)


@pytest.fixture
async def as_warehouse(running_app, client):
    return await signed_in(running_app, Role.WAREHOUSE)


@pytest.fixture
def internal(running_app):
    return {"x-internal-token": running_app.state.settings.internal_api_token}
