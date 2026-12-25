"""What the order service needs from its neighbours, expressed as plain methods."""

from uuid import UUID

from supplyflow_common.errors import ConflictError, ServiceUnavailableError, UnprocessableError
from supplyflow_common.http import ServiceClient


class IdentityClient:
    def __init__(self, http: ServiceClient) -> None:
        self.http = http

    async def get_customer(self, customer_id: UUID) -> dict:
        response = await self.http.request("GET", f"/internal/v1/customers/{customer_id}")
        if response.status_code == 404:
            raise UnprocessableError("That customer does not exist.", code="unknown_customer")
        if response.status_code != 200:
            raise ServiceUnavailableError("Customer details could not be loaded.")
        return response.json()


class InventoryClient:
    def __init__(self, http: ServiceClient) -> None:
        self.http = http

    async def lookup(self, product_ids: list[UUID]) -> dict[UUID, dict]:
        response = await self.http.request(
            "POST", "/internal/v1/products/lookup", json={"product_ids": [str(p) for p in product_ids]}
        )
        if response.status_code != 200:
            raise ServiceUnavailableError("Product details could not be loaded.")
        return {UUID(p["id"]): p for p in response.json()}

    async def reserve(self, order_id: UUID, reference: str, actor: str, items: list[dict]) -> None:
        """Raises ConflictError if inventory refused (nothing is reserved), or
        ServiceUnavailableError if the outcome is unknown. Callers must treat the two differently."""
        response = await self.http.request(
            "POST",
            "/internal/v1/reservations",
            json={
                "order_id": str(order_id),
                "order_reference": reference,
                "actor_name": actor,
                "items": items,
            },
        )
        if response.status_code == 200:
            return
        if response.status_code in (409, 422):
            error = response.json()["error"]
            raise ConflictError(error["message"], code=error["code"], details=error["details"])
        raise ServiceUnavailableError("Stock could not be reserved.")

    async def settle(self, order_id: UUID, action: str, reference: str, actor: str) -> None:
        """`action` is 'release' or 'commit'. Both are safe to repeat."""
        response = await self.http.request(
            "POST",
            f"/internal/v1/reservations/{order_id}/{action}",
            json={"order_reference": reference, "actor_name": actor},
        )
        if response.status_code != 200:
            raise ServiceUnavailableError(f"Inventory answered {response.status_code} to {action}.")
