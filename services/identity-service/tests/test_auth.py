import logging

import pytest

from app.models import User
from app.security import hash_password_sync
from supplyflow_common.auth import COOKIE_NAME, Role
from supplyflow_common.testing import bearer

PASSWORD = "correct-horse-battery"


@pytest.fixture
async def user(running_app, client):
    async with running_app.state.sessionmaker() as session:
        row = User(
            email="ann@test.example",
            full_name="Ann Admin",
            role="admin",
            password_hash=hash_password_sync(PASSWORD),
        )
        session.add(row)
        await session.commit()
        return row


async def login(client, password=PASSWORD, email="ann@test.example"):
    return await client.post("/api/v1/auth/login", json={"email": email, "password": password})


async def test_login_sets_httponly_cookie_and_hides_the_token(client, user):
    response = await login(client, email="Ann@Test.example")
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert COOKIE_NAME in cookie and "httponly" in cookie and "samesite=lax" in cookie
    assert "token" not in response.text and "password" not in response.text
    assert (await client.get("/api/v1/auth/me")).json()["email"] == "ann@test.example"


async def test_wrong_password_and_unknown_email_look_the_same(client, user):
    wrong = await login(client, "nope-nope-nope")
    unknown = await login(client, email="ghost@test.example")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


async def test_repeated_failures_are_rate_limited(client, user):
    for _ in range(5):
        assert (await login(client, "wrong")).status_code == 401
    assert (await login(client)).status_code == 429


async def test_cookie_writes_need_the_client_header(client, user):
    await login(client)
    body = {"email": "x@test.example", "full_name": "Xi", "role": "sales", "password": "long-enough-pw"}
    blocked = await client.post("/api/v1/users", json=body)
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "csrf_header_missing"
    allowed = await client.post("/api/v1/users", json=body, headers={"x-supplyflow-client": "web"})
    assert allowed.status_code == 201


async def test_expired_and_forged_tokens_are_rejected(client, running_app):
    expired = bearer(running_app.state.settings, Role.ADMIN, minutes=-1)
    assert (await client.get("/api/v1/customers", headers=expired)).json()["error"]["code"] == "token_expired"
    forged = {"Authorization": "Bearer eyJhbGciOiJub25lIn0.eyJyb2xlIjoiYWRtaW4ifQ."}
    assert (await client.get("/api/v1/customers", headers=forged)).status_code == 401


async def test_deactivated_admin_loses_all_access_at_once(client, user, as_admin):
    await login(client)
    off = await client.patch(f"/api/v1/users/{user.id}", json={"is_active": False}, headers=as_admin)
    assert off.status_code == 200
    # The cookie still holds a validly signed token, but this service checks the account.
    assert (await client.get("/api/v1/users")).status_code == 401
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    assert (await login(client)).status_code == 401


async def test_role_change_applies_to_existing_sessions(client, user, as_admin):
    await login(client)
    assert (await client.get("/api/v1/users")).status_code == 200
    await client.patch(f"/api/v1/users/{user.id}", json={"role": "sales"}, headers=as_admin)
    assert (await client.get("/api/v1/users")).status_code == 403


async def test_last_admin_cannot_be_removed(client, user):
    await login(client)
    web = {"x-supplyflow-client": "web"}
    for change in ({"role": "sales"}, {"is_active": False}):
        response = await client.patch(f"/api/v1/users/{user.id}", json=change, headers=web)
        assert response.status_code == 409 and response.json()["error"]["code"] == "last_admin"


async def test_only_admins_manage_users(client, as_sales, as_warehouse):
    for headers in (as_sales, as_warehouse):
        assert (await client.get("/api/v1/users", headers=headers)).status_code == 403
    assert (await client.get("/api/v1/users")).status_code == 401


async def test_passwords_never_reach_logs_or_validation_errors(client, user, caplog):
    caplog.set_level(logging.DEBUG)
    await login(client)
    response = await client.post("/api/v1/auth/login", json={"email": "bad", "password": PASSWORD})
    assert response.status_code == 422
    assert PASSWORD not in response.text and PASSWORD not in caplog.text
