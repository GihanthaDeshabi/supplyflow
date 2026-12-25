import pytest

ADDRESS = {"line1": "1 Mill Lane", "city": "Ashcombe", "postal_code": "AS7 1QT"}


def customer(**overrides):
    return {
        "company_name": "Copper Ladle",
        "contact_person": "Nadia Kim",
        "email": "orders@copper.example",
        "phone": "+1 555 0100",
        "customer_type": "restaurant",
        "billing_address": ADDRESS,
        "delivery_address": ADDRESS,
    } | overrides


async def create(client, headers, **overrides):
    return await client.post("/api/v1/customers", json=customer(**overrides), headers=headers)


async def test_create_read_update_and_deactivate(client, as_sales, as_admin):
    created = await create(client, as_sales)
    assert created.status_code == 201
    url = f"/api/v1/customers/{created.json()['id']}"
    assert created.json()["number"] == 1

    moved = ADDRESS | {"line1": "9 Canal Walk"}
    updated = await client.patch(
        url, json={"phone": "+1 555 0199", "delivery_address": moved}, headers=as_sales
    )
    assert updated.json()["phone"] == "+1 555 0199"
    assert updated.json()["delivery_address"]["line1"] == "9 Canal Walk"
    assert updated.json()["billing_address"]["line1"] == "1 Mill Lane"

    await client.patch(url, json={"is_active": False}, headers=as_sales)
    assert (await client.get("/api/v1/customers/stats", headers=as_sales)).json() == {"total": 1, "active": 0}

    logs = (await client.get("/api/v1/audit/identity", headers=as_admin)).json()["items"]
    assert [entry["action"] for entry in logs] == [
        "customer.deactivated",
        "customer.updated",
        "customer.created",
    ]


async def test_email_is_unique_regardless_of_case(client, as_sales):
    await create(client, as_sales)
    duplicate = await create(client, as_sales, email="ORDERS@copper.example")
    assert duplicate.status_code == 409 and duplicate.json()["error"]["code"] == "email_taken"


@pytest.mark.parametrize(
    "bad", [{"email": "nope"}, {"phone": "abc"}, {"customer_type": "bank"}, {"company_name": "  "}]
)
async def test_invalid_input_names_the_field(client, as_sales, bad):
    response = await create(client, as_sales, **bad)
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == next(iter(bad))


async def test_search_filter_and_pagination(client, as_sales):
    for i in range(5):
        kind = "cafe" if i % 2 else "hotel"
        await create(client, as_sales, company_name=f"Shop {i}", email=f"s{i}@x.example", customer_type=kind)
    await create(client, as_sales, company_name="100% Fresh")

    async def names(**params):
        return (await client.get("/api/v1/customers", params=params, headers=as_sales)).json()

    page = await names(search="shop", page_size=2, page=2)
    assert [c["company_name"] for c in page["items"]] == ["Shop 2", "Shop 3"]
    assert page["meta"] == {"page": 2, "page_size": 2, "total": 5, "total_pages": 3}
    assert (await names(customer_type="cafe"))["meta"]["total"] == 2
    # A literal % must not act as a wildcard, and SQL in a search is just text.
    assert (await names(search="%"))["meta"]["total"] == 1
    assert (await names(search="' OR 1=1 --"))["meta"]["total"] == 0


async def test_role_and_internal_access(client, as_sales, as_warehouse, internal):
    created = (await create(client, as_sales)).json()
    assert (await client.get("/api/v1/customers", headers=as_warehouse)).status_code == 403
    path = f"/internal/v1/customers/{created['id']}"
    assert (await client.get(path, headers=as_sales)).status_code == 401
    assert (await client.get(path, headers=internal)).status_code == 200
