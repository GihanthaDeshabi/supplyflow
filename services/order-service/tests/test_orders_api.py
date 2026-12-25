"""The database is real. The two neighbouring services are replaced at the HTTP level by a small
fake that follows the same contract and can be told to fail in specific ways."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select, update

from app import services
from app.clients import IdentityClient, InventoryClient
from app.models import OrderAttempt
from app.recovery import recover_once
from supplyflow_common.http import ServiceClient

CUSTOMER, PRODUCT = str(uuid4()), str(uuid4())


class FakeNeighbours:
    def __init__(self):
        self.stock = 10
        self.reservations: dict[str, tuple[str, int]] = {}
        self.customer_active = True
        self.fail: dict[str, str] = {}  # action -> "timeout" | "error" | "timeout_after_work"
        self.calls: list[str] = []

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["x-internal-token"] and request.headers["x-request-id"]
        path = request.url.path
        await asyncio.sleep(0.01)
        if "/customers/" in path:
            address = {"line1": "1 Mill Lane", "city": "Ashcombe", "postal_code": "AS7"}
            return httpx.Response(
                200,
                json={
                    "company_name": "Copper",
                    "is_active": self.customer_active,
                    "delivery_address": address,
                },
            )
        if path.endswith("/lookup"):
            product = {"id": PRODUCT, "sku": "MILK-1", "name": "Milk", "unit": "box",
                       "unit_price": "4.50", "is_active": True}  # fmt: skip
            return httpx.Response(200, json=[product])
        action = "reserve" if path.endswith("/reservations") else path.rsplit("/", 1)[1]
        self.calls.append(action)
        failure = self.fail.get(action)
        if failure == "timeout":
            raise httpx.ReadTimeout("fake")
        if failure == "error":
            return httpx.Response(503, json={})
        response = getattr(self, f"_{action}")(request)
        if failure == "timeout_after_work":
            raise httpx.ReadTimeout("fake")
        return response

    def _reserve(self, request):
        body = json.loads(request.content)
        order_id, quantity = body["order_id"], body["items"][0]["quantity"]
        state = self.reservations.get(order_id)
        if state and state[0] == "released":
            return self._refuse("reservation_released")
        if not state:
            if quantity > self.stock:
                return self._refuse("insufficient_stock")
            self.stock -= quantity
            self.reservations[order_id] = ("active", quantity)
        return httpx.Response(200, json={})

    def _release(self, request):
        order_id = request.url.path.split("/")[-2]
        state, quantity = self.reservations.get(order_id, ("none", 0))
        if state == "active":
            self.stock += quantity
        self.reservations[order_id] = ("released", quantity)
        return httpx.Response(200, json={})

    def _commit(self, request):
        order_id = request.url.path.split("/")[-2]
        self.reservations[order_id] = ("committed", self.reservations[order_id][1])
        return httpx.Response(200, json={})

    @staticmethod
    def _refuse(code):
        return httpx.Response(409, json={"error": {"code": code, "message": code, "details": []}})


@pytest.fixture
def fake(running_app, client):
    neighbours = FakeNeighbours()
    transport = httpx.MockTransport(neighbours)

    def http(name):
        return ServiceClient(name, "http://fake", "t" * 24, attempts=2, transport=transport)

    before = running_app.state.identity, running_app.state.inventory
    running_app.state.identity = IdentityClient(http("identity"))
    running_app.state.inventory = InventoryClient(http("inventory"))
    yield neighbours
    running_app.state.identity, running_app.state.inventory = before


@pytest.fixture
def place(client, as_sales):
    async def _place(key=None, quantity=2, headers=None, **extra):
        body = {"customer_id": CUSTOMER, "items": [{"product_id": PRODUCT, "quantity": quantity}]} | extra
        key_header = {"Idempotency-Key": key or uuid4().hex}
        return await client.post("/api/v1/orders", json=body, headers=(headers or as_sales) | key_header)

    return _place


@pytest.fixture
def recover(running_app, fake):
    async def _recover(stale=0):
        async with running_app.state.sessionmaker() as session:
            return await recover_once(session, running_app.state.inventory, stale)

    return _recover


async def attempts(running_app) -> list[str]:
    async with running_app.state.sessionmaker() as session:
        return list(await session.scalars(select(OrderAttempt.state)))


async def test_create_prices_on_the_server_and_reserves_stock(client, fake, place, as_admin):
    response = await place(quantity=3)
    assert response.status_code == 201
    order = response.json()
    assert (order["subtotal"], order["tax"], order["total"]) == ("13.50", "1.08", "14.58")
    assert order["status"] == "pending" and order["order_number"].startswith("SF-")
    assert order["delivery_address"] == "1 Mill Lane, Ashcombe, AS7"
    assert fake.stock == 7
    listed = (await client.get("/api/v1/orders", headers=as_admin)).json()["items"][0]
    assert listed["item_count"] == 1


async def test_client_supplied_prices_are_rejected(place, fake):
    assert (await place(total="0.01")).status_code == 422


async def test_same_key_returns_the_same_order(place, fake):
    first, second = await place(key="key-12345"), await place(key="key-12345")
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["id"] == second.json()["id"]
    assert fake.stock == 8
    assert (await place(key="key-12345", quantity=5)).json()["error"]["code"] == "idempotency_mismatch"


async def test_double_click_creates_one_order(client, place, fake, as_admin):
    responses = await asyncio.gather(*(place(key="key-double") for _ in range(6)))
    assert [r.status_code for r in responses].count(201) == 1
    assert {r.status_code for r in responses} <= {200, 201, 409}
    assert (await client.get("/api/v1/orders", headers=as_admin)).json()["meta"]["total"] == 1
    assert fake.stock == 8


async def test_insufficient_stock_leaves_nothing_and_key_can_be_retried(running_app, place, fake):
    fake.stock = 1
    response = await place(key="key-retry")
    assert response.status_code == 409 and response.json()["error"]["code"] == "insufficient_stock"
    assert await attempts(running_app) == ["rejected"]
    fake.stock = 10
    assert (await place(key="key-retry")).status_code == 201


async def test_inactive_customer_is_refused_before_touching_stock(place, fake):
    fake.customer_active = False
    assert (await place()).json()["error"]["code"] == "inactive_customer"
    assert fake.calls == []


async def test_lost_reserve_response_is_compensated(running_app, place, fake):
    """Inventory reserved the stock, but its answer never arrived."""
    fake.fail["reserve"] = "timeout_after_work"
    assert (await place()).status_code == 503
    assert fake.stock == 10
    assert fake.calls == ["reserve", "reserve", "release"]  # one bounded retry, then undo
    assert await attempts(running_app) == ["compensated"]


async def test_compensation_is_finished_by_recovery(running_app, place, fake, recover):
    fake.fail = {"reserve": "timeout_after_work", "release": "timeout"}
    assert (await place(key="key-outage")).status_code == 503
    assert fake.stock == 8  # held for now, but not forgotten
    assert await attempts(running_app) == ["compensating"]
    assert (await place(key="key-outage")).json()["error"]["code"] == "order_in_progress"
    fake.fail = {}
    assert (await recover())["compensated"] == 1
    assert fake.stock == 10
    assert (await place(key="key-outage")).status_code == 201


async def test_failure_while_saving_releases_the_stock(running_app, place, fake, monkeypatch):
    async def broken(*_):
        raise RuntimeError("disk full")

    monkeypatch.setattr(services.OrderService, "_save", broken)
    response = await place()
    assert response.status_code == 500 and "disk full" not in response.text
    assert fake.stock == 10
    assert await attempts(running_app) == ["compensated"]


async def test_crash_between_reserve_and_save_is_recovered(running_app, place, fake, recover):
    """Simulated by rewinding a finished attempt to the state a killed process leaves behind."""
    order_id = (await place()).json()["id"]
    async with running_app.state.sessionmaker() as session:
        old = datetime.now(UTC) - timedelta(minutes=5)
        await session.execute(update(OrderAttempt).values(state="started", updated_at=old))
        await session.commit()
    assert (await recover(stale=60))["compensated"] == 1
    assert fake.reservations[order_id][0] == "released"


async def test_recovery_leaves_running_requests_alone(running_app, place, fake, recover):
    await place()
    async with running_app.state.sessionmaker() as session:
        await session.execute(update(OrderAttempt).values(state="started", updated_at=datetime.now(UTC)))
        await session.commit()
    assert (await recover(stale=60))["compensated"] == 0


async def test_full_lifecycle_by_role(client, place, fake, as_sales, as_warehouse):
    url = f"/api/v1/orders/{(await place()).json()['id']}"

    async def move(status, headers):
        return await client.patch(f"{url}/status", json={"status": status}, headers=headers)

    assert (await move("shipped", as_warehouse)).status_code == 409  # steps cannot be skipped
    assert (await move("confirmed", as_warehouse)).status_code == 403
    assert (await move("confirmed", as_sales)).status_code == 200
    assert (await move("processing", as_warehouse)).status_code == 200
    for _ in range(2):  # repeating a request is harmless
        assert (await move("shipped", as_warehouse)).status_code == 200
    assert fake.calls.count("commit") == 1
    cancel = await client.post(f"{url}/cancel", json={"reason": "too late"}, headers=as_sales)
    assert cancel.status_code == 409
    done = (await move("delivered", as_warehouse)).json()
    assert [h["to_status"] for h in done["history"]] == [
        "pending", "confirmed", "processing", "shipped", "delivered",
    ]  # fmt: skip


async def test_cancel_releases_stock_once_and_refunds(client, place, fake, as_sales):
    url = f"/api/v1/orders/{(await place()).json()['id']}"
    await client.patch(f"{url}/payment", json={"payment_status": "paid"}, headers=as_sales)
    for _ in range(2):
        response = await client.post(f"{url}/cancel", json={"reason": "Changed mind"}, headers=as_sales)
        assert response.status_code == 200
    order = response.json()
    assert (order["status"], order["payment_status"], order["stock_synced"]) == (
        "cancelled",
        "refunded",
        True,
    )
    assert fake.stock == 10 and fake.calls.count("release") == 1


async def test_cancel_during_inventory_outage_is_delivered_later(client, place, fake, recover, as_sales):
    url = f"/api/v1/orders/{(await place()).json()['id']}"
    fake.fail["release"] = "error"
    order = (await client.post(f"{url}/cancel", json={"reason": "No longer needed"}, headers=as_sales)).json()
    assert order["status"] == "cancelled" and order["stock_synced"] is False
    assert fake.stock == 8
    fake.fail = {}
    assert (await recover())["delivered"] == 1
    assert fake.stock == 10
    assert (await client.get(url, headers=as_sales)).json()["stock_synced"] is True


async def test_simultaneous_ship_and_cancel_has_one_winner(client, place, fake, as_admin):
    order_id = (await place()).json()["id"]
    url = f"/api/v1/orders/{order_id}"
    for status in ("confirmed", "processing"):
        await client.patch(f"{url}/status", json={"status": status}, headers=as_admin)
    ship, cancel = await asyncio.gather(
        client.patch(f"{url}/status", json={"status": "shipped"}, headers=as_admin),
        client.post(f"{url}/cancel", json={"reason": "race test"}, headers=as_admin),
    )
    assert sorted([ship.status_code, cancel.status_code]) == [200, 409]
    assert len([c for c in fake.calls if c in ("commit", "release")]) == 1


async def test_reports_match_orders_and_refresh_after_changes(client, place, fake, as_sales, as_warehouse):
    today = datetime.now(UTC).date().isoformat()
    period = {"date_from": today, "date_to": today}
    keep, drop = (await place(quantity=2)).json(), (await place(quantity=4)).json()

    async def report():
        return (await client.get("/api/v1/reports/sales", params=period, headers=as_sales)).json()

    before = await report()
    assert before["totals"]["orders"] == 2
    assert before["top_products"][0]["units"] == 6
    await client.post(f"/api/v1/orders/{drop['id']}/cancel", json={"reason": "test"}, headers=as_sales)
    after = await report()  # would still be the cached copy without invalidation
    assert after["totals"]["revenue"] == keep["total"] == after["revenue_by_date"][0]["revenue"]
    counts = {s["status"]: s["orders"] for s in after["orders_by_status"]}
    assert counts["pending"] == 1 and counts["cancelled"] == 1

    assert (await client.get("/api/v1/reports/sales", params=period, headers=as_warehouse)).status_code == 403
    csv = await client.get(
        "/api/v1/reports/sales/export", params=period | {"kind": "top-products"}, headers=as_sales
    )
    assert csv.headers["content-type"].startswith("text/csv") and "MILK-1,Milk,2,9.00" in csv.text


async def test_access_rules(client, place, fake, as_warehouse):
    assert (await place(headers=as_warehouse)).status_code == 403
    assert (await client.get("/api/v1/orders")).status_code == 401
    assert (await client.get(f"/api/v1/orders/{UUID(int=0)}", headers=as_warehouse)).status_code == 404
