import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import fakeredis
import pytest

from app.models import Category
from supplyflow_common.cache import Cache


@pytest.fixture
async def category(running_app, client):
    async with running_app.state.sessionmaker() as session:
        row = Category(name="Dairy", slug="dairy")
        session.add(row)
        await session.commit()
        return str(row.id)


@pytest.fixture
def make_product(client, category, as_admin):
    async def _make(sku="MILK-1", stock=10, **extra):
        body = {
            "sku": sku, "name": f"Product {sku}", "category_id": category, "unit_price": "4.50",
            "unit": "box", "opening_stock": stock, "reorder_level": 3,
        } | extra  # fmt: skip
        response = await client.post("/api/v1/products", json=body, headers=as_admin)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    return _make


@pytest.fixture
def api(client, internal, as_admin):
    class Api:
        async def reserve(self, order_id, **quantities):
            items = [{"product_id": p, "quantity": q} for p, q in quantities["items"].items()]
            body = {"order_id": order_id, "order_reference": "SF-1", "actor_name": "T", "items": items}
            return await client.post("/internal/v1/reservations", json=body, headers=internal)

        async def settle(self, order_id, action):
            body = {"order_reference": "SF-1", "actor_name": "T"}
            return await client.post(
                f"/internal/v1/reservations/{order_id}/{action}", json=body, headers=internal
            )

        async def level(self, product_id):
            row = (await client.get(f"/api/v1/inventory/{product_id}", headers=as_admin)).json()
            return row["available_quantity"], row["reserved_quantity"]

    return Api()


async def test_product_lifecycle(client, make_product, as_admin, as_sales):
    product_id = await make_product(sku="milk-1")
    url = f"/api/v1/products/{product_id}"
    assert (await client.get(url, headers=as_sales)).json()["sku"] == "MILK-1"
    changed = await client.patch(url, json={"unit_price": "5.25", "is_active": False}, headers=as_admin)
    assert changed.json()["unit_price"] == "5.25" and changed.json()["is_active"] is False
    assert (await client.patch(url, json={"unit_price": "1"}, headers=as_sales)).status_code == 403


async def test_duplicate_sku_and_bad_price(client, make_product, category, as_admin):
    await make_product()
    body = {"sku": "milk-1", "name": "Copy", "category_id": category, "unit_price": "1.00", "unit": "box"}
    assert (await client.post("/api/v1/products", json=body, headers=as_admin)).status_code == 409
    for price in ("0", "-1", "1.999"):
        bad = body | {"sku": "NEW-1", "unit_price": price}
        assert (await client.post("/api/v1/products", json=bad, headers=as_admin)).status_code == 422


async def test_product_list_cache_is_invalidated_by_changes(client, make_product, as_admin):
    product_id = await make_product()

    async def price():
        page = (await client.get("/api/v1/products", headers=as_admin)).json()
        return page["items"][0]["unit_price"]

    assert await price() == "4.50"
    await client.patch(f"/api/v1/products/{product_id}", json={"unit_price": "9.99"}, headers=as_admin)
    assert await price() == "9.99"


async def test_cache_works_against_redis_and_survives_its_loss():
    server = fakeredis.FakeServer()
    cache = Cache("", "t", backend=fakeredis.FakeAsyncRedis(server=server, decode_responses=True))
    calls = 0

    async def load():
        nonlocal calls
        calls += 1
        return {"calls": calls}

    assert await cache.get_or_set("ns", 1, 60, load) == await cache.get_or_set("ns", 1, 60, load)
    await cache.invalidate("ns")
    assert await cache.get_or_set("ns", 1, 60, load) == {"calls": 2}
    assert [await cache.hit("limit", 60) for _ in range(3)] == [1, 2, 3]
    server.connected = False
    assert await cache.get_or_set("ns", 1, 60, load) == {"calls": 3}
    await cache.invalidate("ns")
    assert await cache.ping() is False


async def test_adjustments_write_movements_and_never_go_negative(client, make_product, api, as_warehouse):
    product_id = await make_product(stock=10)

    async def adjust(kind, quantity):
        body = {"product_id": product_id, "kind": kind, "quantity": quantity, "reason": "Stock count"}
        return await client.post("/api/v1/inventory/adjustments", json=body, headers=as_warehouse)

    assert (await adjust("receipt", 5)).json()["available_quantity"] == 15
    assert (await adjust("adjustment", -15)).json()["state"] == "out"
    assert (await adjust("adjustment", -1)).status_code == 409
    assert (await adjust("receipt", -1)).status_code == 422
    assert await api.level(product_id) == (0, 0)
    ledger = (await client.get("/api/v1/inventory/movements", headers=as_warehouse)).json()["items"]
    assert sorted(m["available_delta"] for m in ledger) == [-15, 5, 10]


async def test_low_stock_lists_most_urgent_first(client, make_product, as_sales):
    await make_product("FINE-1", stock=50)
    await make_product("LOW-1", stock=2)
    await make_product("OUT-1", stock=0)
    rows = (await client.get("/api/v1/inventory/low-stock", headers=as_sales)).json()["items"]
    assert [(r["sku"], r["state"]) for r in rows] == [("OUT-1", "out"), ("LOW-1", "low")]


async def test_reservation_is_all_or_nothing(make_product, api):
    plenty, scarce = await make_product("A-10", stock=10), await make_product("B-10", stock=1)
    response = await api.reserve(str(uuid4()), items={plenty: 5, scarce: 2})
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "insufficient_stock"
    assert error["details"] == [{"product_id": scarce, "requested": 2, "available": 1}]
    assert await api.level(plenty) == (10, 0)


async def test_repeated_calls_change_stock_once(make_product, api):
    product_id, order_id = await make_product(), str(uuid4())
    for _ in range(3):
        assert (await api.reserve(order_id, items={product_id: 4})).status_code == 200
    assert await api.level(product_id) == (6, 4)
    for _ in range(3):
        assert (await api.settle(order_id, "commit")).status_code == 200
    assert await api.level(product_id) == (6, 0)
    assert (await api.settle(order_id, "release")).status_code == 409


async def test_late_reserve_after_release_is_refused(make_product, api):
    """The order service timed out and released first; then its original request arrives."""
    product_id, order_id = await make_product(), str(uuid4())
    assert (await api.settle(order_id, "release")).status_code == 200
    late = await api.reserve(order_id, items={product_id: 4})
    assert late.status_code == 409 and late.json()["error"]["code"] == "reservation_released"
    assert await api.level(product_id) == (10, 0)


async def test_concurrent_orders_cannot_oversell(make_product, api):
    product_id = await make_product(stock=10)
    responses = await asyncio.gather(*(api.reserve(str(uuid4()), items={product_id: 3}) for _ in range(12)))
    codes = [r.status_code for r in responses]
    assert codes.count(200) == 3 and codes.count(409) == 9
    assert await api.level(product_id) == (1, 9)


async def test_same_order_sent_concurrently_reserves_once(make_product, api):
    product_id, order_id = await make_product(stock=10), str(uuid4())
    responses = await asyncio.gather(*(api.reserve(order_id, items={product_id: 4}) for _ in range(6)))
    assert {r.status_code for r in responses} == {200}
    assert await api.level(product_id) == (6, 4)


async def test_opposite_lock_orders_do_not_deadlock(make_product, api):
    a, b = await make_product("A-10", stock=100), await make_product("B-10", stock=100)
    orders = [{a: 1, b: 1}, {b: 1, a: 1}] * 8
    responses = await asyncio.gather(*(api.reserve(str(uuid4()), items=o) for o in orders))
    assert {r.status_code for r in responses} == {200}
    assert await api.level(a) == await api.level(b) == (84, 16)


async def test_movement_summary_has_a_row_for_every_day(client, make_product, as_sales):
    await make_product(stock=10)
    today = datetime.now(UTC).date()
    period = {"date_from": str(today - timedelta(days=9)), "date_to": str(today)}
    rows = (await client.get("/api/v1/inventory/movements/summary", params=period, headers=as_sales)).json()
    assert len(rows) == 10
    assert [r["received"] for r in rows] == [0] * 9 + [10]


async def test_access_rules(client, make_product, as_sales):
    product_id = await make_product()
    body = {"product_id": product_id, "kind": "receipt", "quantity": 1, "reason": "test"}
    assert (
        await client.post("/api/v1/inventory/adjustments", json=body, headers=as_sales)
    ).status_code == 403
    assert (await client.get("/api/v1/inventory/movements", headers=as_sales)).status_code == 403
    url = "/internal/v1/products/lookup"
    assert (await client.post(url, json={"product_ids": [product_id]}, headers=as_sales)).status_code == 401
