"""Load test for a running SupplyFlow, through the gateway. See docs/PERFORMANCE.md.

It places real orders in the demo database. Run `python scripts/dev.py seed` afterwards."""

import os
import random
import uuid
from datetime import UTC, datetime, timedelta

from locust import HttpUser, between, task


class Employee(HttpUser):
    """Mostly looks things up, sometimes places an order."""

    wait_time = between(0.5, 1.5)

    def on_start(self) -> None:
        self.client.headers["X-SupplyFlow-Client"] = "locust"
        credentials = {"email": "sales@supplyflow.example", "password": os.environ["DEMO_PASSWORD"]}
        self.client.post("/api/v1/auth/login", json=credentials, name="POST /auth/login")
        self.customers = [
            c["id"]
            for c in self.client.get("/api/v1/customers?is_active=true&page_size=50", name="setup").json()[
                "items"
            ]
        ]
        self.products = [
            s["product_id"]
            for s in self.client.get("/api/v1/inventory?state=ok&page_size=50", name="setup").json()["items"]
        ]

    @task(5)
    def browse_orders(self) -> None:
        self.client.get(f"/api/v1/orders?page={random.randint(1, 5)}", name="GET /orders")

    @task(4)
    def browse_products(self) -> None:
        self.client.get("/api/v1/products?page_size=24", name="GET /products (cached)")

    @task(4)
    def check_stock(self) -> None:
        self.client.get(f"/api/v1/inventory?page={random.randint(1, 3)}", name="GET /inventory")

    @task(2)
    def report(self) -> None:
        today = datetime.now(UTC).date()
        params = {"date_from": str(today - timedelta(days=89)), "date_to": str(today)}
        self.client.get("/api/v1/reports/sales", params=params, name="GET /reports/sales (cached)")

    @task(1)
    def place_order(self) -> None:
        body = {
            "customer_id": random.choice(self.customers),
            "items": [{"product_id": p, "quantity": 1} for p in random.sample(self.products, 2)],
        }
        headers = {"Idempotency-Key": uuid.uuid4().hex}
        with self.client.post(
            "/api/v1/orders", json=body, headers=headers, name="POST /orders", catch_response=True
        ) as response:
            # Running out of stock is a correct answer, not a failure.
            if response.status_code == 409 and response.json()["error"]["code"] == "insufficient_stock":
                response.success()
