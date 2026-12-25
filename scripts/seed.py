"""Loads demo data by simulating six months of trading.

Orders, reservations, restocks and shipments are replayed in time order through one ledger, so
stock levels, movements, order states and reports all agree. The script verifies that at the end.

It writes to all three databases directly. Only an offline script may do that; the services never do.
"""

import asyncio
import heapq
import itertools
import json
import os
import random
import re
import sys
import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

import asyncpg
from argon2 import PasswordHasher

rng = random.Random(2026)
NOW = datetime.now(UTC).replace(microsecond=0)
TAX_RATE = Decimal(os.environ.get("TAX_RATE", "0.08"))
CENT = Decimal("0.01")
ORDERS = 150
DAYS = 180
FIRST_NUMBER = 10001
# Without accounts nobody could sign in, and every product needs a category.
KEPT_WHEN_EMPTY = {"users", "categories"}
_ns = uuid.UUID("6f1d3c1e-7a55-4b57-9d7e-5b1f0c2a9e10")


def uid(*parts: object) -> uuid.UUID:
    return uuid.uuid5(_ns, ":".join(map(str, parts)))


USERS = [
    ("admin@supplyflow.example", "Amara Perera", "admin"),
    ("sales@supplyflow.example", "Daniel Costa", "sales"),
    ("warehouse@supplyflow.example", "Mei Tanaka", "warehouse"),
]
ADMIN, SALES, WAREHOUSE = ((uid("user", e), n) for e, n, _ in USERS)

# (name, SKU prefix, [(product, unit, price, typical order quantity)])
CATALOG = [
    ("Fresh Produce", "PRD", [
        ("Vine Tomatoes", "5 kg crate", "14.50", 10), ("Baby Spinach", "1 kg bag", "7.80", 12),
        ("Hass Avocados", "case of 20", "26.40", 6), ("Red Onions", "10 kg sack", "11.20", 8),
        ("Carrots", "10 kg sack", "9.60", 8), ("Lemons", "case of 50", "18.90", 5),
        ("Garden Cucumbers", "case of 12", "10.75", 9), ("Button Mushrooms", "3 kg box", "15.30", 7),
    ]),
    ("Dairy Products", "DRY", [
        ("Whole Milk", "10 L box", "12.40", 14), ("Unsalted Butter", "5 kg block", "38.50", 5),
        ("Mature Cheddar", "2.5 kg block", "24.90", 6), ("Mozzarella, Shredded", "2 kg bag", "17.60", 9),
        ("Greek Yogurt", "5 kg tub", "19.80", 6), ("Double Cream", "2 L bottle", "11.90", 8),
        ("Free-Range Eggs", "tray of 60", "16.20", 12),
    ]),
    ("Beverages", "BEV", [
        ("Espresso Beans, Dark Roast", "1 kg bag", "21.50", 12), ("Ceylon Black Tea", "500 g tin", "13.75", 7),
        ("Orange Juice, Pressed", "case of 12", "28.80", 6), ("Sparkling Water", "case of 24", "15.60", 14),
        ("Oat Drink, Barista", "case of 6", "14.40", 11), ("Ginger Beer", "case of 24", "27.30", 5),
        ("Coconut Water", "case of 12", "22.20", 5),
    ]),
    ("Frozen Foods", "FRZ", [
        ("Skin-On Fries", "10 kg case", "22.75", 11), ("Garden Peas", "10 kg case", "18.30", 5),
        ("Prawns, Peeled", "2 kg bag", "42.60", 5), ("Mixed Berries", "5 kg case", "31.20", 5),
        ("Puff Pastry Sheets", "case of 20", "24.10", 4), ("Vanilla Ice Cream", "10 L tub", "29.90", 5),
        ("White Fish Fillets", "5 kg case", "47.50", 5),
    ]),
    ("Dry Goods", "DGD", [
        ("Basmati Rice", "20 kg sack", "36.80", 7), ("Bread Flour", "25 kg sack", "23.40", 8),
        ("Penne Pasta", "10 kg case", "17.90", 7), ("Extra Virgin Olive Oil", "5 L tin", "44.20", 6),
        ("Chopped Tomatoes", "case of 6 tins", "13.20", 11), ("Chickpeas", "case of 6 tins", "11.60", 7),
        ("Sea Salt Flakes", "1.5 kg tub", "12.10", 4), ("Caster Sugar", "25 kg sack", "27.60", 4),
    ]),
    ("Bakery Products", "BKY", [
        ("Sourdough Loaf", "case of 8", "25.20", 9), ("Brioche Burger Buns", "case of 48", "21.80", 9),
        ("Butter Croissants", "case of 60", "39.60", 7), ("Flour Tortillas", "case of 72", "16.80", 5),
        ("Ciabatta Rolls", "case of 40", "19.40", 7), ("Chocolate Brownies", "tray of 24", "28.50", 4),
        ("Pita Bread", "case of 60", "14.90", 5),
    ]),
    ("Cleaning Supplies", "CLN", [
        ("Dish Soap Concentrate", "5 L can", "15.90", 4), ("Food-Safe Sanitiser", "5 L can", "19.70", 5),
        ("Blue Paper Roll", "pack of 6", "17.30", 6), ("Nitrile Gloves", "box of 200", "12.80", 8),
        ("Heavy-Duty Degreaser", "5 L can", "22.40", 3), ("Bin Liners, 100 L", "roll of 200", "24.60", 4),
    ]),
]  # fmt: skip

CUSTOMERS = [
    ("The Copper Ladle", "restaurant"), ("Harbour & Vine", "restaurant"), ("Saffron Table", "restaurant"),
    ("Olive Court Kitchen", "restaurant"), ("Blue Lantern Bistro", "restaurant"),
    ("Tamarind House", "restaurant"), ("Ember Grill Room", "restaurant"), ("Little Fig Trattoria", "restaurant"),
    ("North Quay Seafood", "restaurant"), ("Juniper & Rye", "restaurant"),
    ("Grand Meridian Hotel", "hotel"), ("Seabreeze Resort", "hotel"), ("The Alder Hotel", "hotel"),
    ("Lakeview Lodge", "hotel"), ("Palm Terrace Suites", "hotel"), ("Hillcrest Manor", "hotel"),
    ("FreshLane Market", "supermarket"), ("Corner Basket", "supermarket"), ("GreenCart Foods", "supermarket"),
    ("Daily Harvest Stores", "supermarket"), ("Sunrise Superette", "supermarket"),
    ("Morning Ritual Coffee", "cafe"), ("Paper Crane Café", "cafe"), ("The Daily Crumb", "cafe"),
    ("Second Cup Social", "cafe"), ("Willow & Bean", "cafe"), ("Rooftop Roasters", "cafe"),
    ("Brightside Catering", "other"), ("Eastfield School Kitchen", "other"), ("Vista Event Dining", "other"),
]  # fmt: skip
FIRST = [
    "Nadia",
    "Omar",
    "Leah",
    "Ravi",
    "Sofia",
    "Jonas",
    "Priya",
    "Elena",
    "Marcus",
    "Hana",
    "Theo",
    "Imani",
    "Felix",
    "Zara",
    "Noah",
]
LAST = [
    "Fernando",
    "Haddad",
    "Bergstrom",
    "Mendes",
    "Okafor",
    "Silva",
    "Novak",
    "Rahman",
    "Laurent",
    "Kim",
    "Walsh",
    "Diaz",
]
STREETS = ["Harbour Road", "Mill Lane", "Station Street", "Orchard Avenue", "Kings Parade", "Canal Walk"]
CITIES = [("Port Ellison", "PE1"), ("Marlow Bay", "MB4"), ("Kingsferry", "KF2"), ("Ashcombe", "AS7")]
ORDER_WEIGHT = {"hotel": 5, "supermarket": 5, "restaurant": 3, "cafe": 2, "other": 1}
QUANTITY_FACTOR = {"hotel": 1.5, "supermarket": 2.0, "restaurant": 1.0, "cafe": 0.6, "other": 0.9}


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, ROUND_HALF_UP)


def audit(at, actor, action, entity, entity_id, summary, details=None) -> tuple:
    return (
        uuid.UUID(int=rng.getrandbits(128), version=4), at, actor[0], actor[1], action, entity,
        str(entity_id), summary, json.dumps(details or {}), "seed",
    )  # fmt: skip


AUDIT_COLUMNS = [
    "id", "created_at", "actor_id", "actor_name", "action", "entity_type", "entity_id", "summary",
    "details", "request_id",
]  # fmt: skip


def build() -> dict[str, dict[str, tuple[list[str], list[tuple]]]]:
    opening = NOW - timedelta(days=DAYS + 5)
    identity_audit, inventory_audit, order_audit = [], [], []

    hasher = PasswordHasher()
    users = [
        (uid("user", e), e, n, hasher.hash(os.environ["DEMO_PASSWORD"]), r, True, opening, opening)
        for e, n, r in USERS
    ]

    customers, addresses, customer_info = [], [], []
    for i, (company, kind) in enumerate(CUSTOMERS):
        cid = uid("customer", company)
        slug = re.sub(r"[^a-z]+", "-", company.lower().replace("é", "e")).strip("-")
        city, code = CITIES[i % len(CITIES)]
        joined = opening + timedelta(hours=i)
        address = (f"{rng.randint(2, 180)} {rng.choice(STREETS)}", city, f"{code} {rng.randint(1, 9)}QT")
        contact = f"{FIRST[i % len(FIRST)]} {LAST[(i * 5) % len(LAST)]}"
        active = company not in ("Sunrise Superette", "Hillcrest Manor")
        customers.append(
            (
                cid,
                company,
                contact,
                f"orders@{slug}.example",
                f"+1 555 01{i:02d}",
                kind,
                active,
                joined,
                joined,
            )
        )
        addresses += [(uid("addr", k, company), cid, k, *address) for k in ("billing", "delivery")]
        customer_info.append((cid, company, kind, ", ".join(address), active))
        identity_audit.append(
            audit(joined, SALES, "customer.created", "customer", cid, f"Added customer {company}")
        )

    categories, products, product_info = [], [], []
    for name, prefix, entries in CATALOG:
        cat_id = uid("category", name)
        categories.append((cat_id, name, name.lower().replace(" ", "-")))
        for n, (pname, unit, price, typical) in enumerate(entries, 1):
            pid, sku = uid("product", pname), f"{prefix}-{n:03d}"
            description = f"{pname}, supplied per {unit}. {name} range for professional kitchens and retail."
            products.append(
                (pid, sku, pname, description, cat_id, Decimal(price), unit, True, opening, opening)
            )
            product_info.append(
                {
                    "id": pid,
                    "sku": sku,
                    "name": pname,
                    "unit": unit,
                    "price": Decimal(price),
                    "typical": typical,
                }
            )
            inventory_audit.append(
                audit(opening, ADMIN, "product.created", "product", pid, f"Added product {pname} ({sku})")
            )

    # --- the ledger ---
    available, reserved = defaultdict(int), defaultdict(int)
    reorder = {p["id"]: p["typical"] * 4 for p in product_info}
    by_id = {p["id"]: p for p in product_info}
    movements = []

    def move(at, pid, kind, d_available, d_reserved, reason, actor, order=None) -> None:
        available[pid] += d_available
        reserved[pid] += d_reserved
        assert available[pid] >= 0 and reserved[pid] >= 0
        movements.append(
            (uuid.UUID(int=rng.getrandbits(128), version=4), pid, kind, d_available, d_reserved,
             available[pid], reserved[pid], reason, order and order["id"], order and order["number"],
             actor[1], at)
        )  # fmt: skip

    for p in product_info:
        move(opening, p["id"], "receipt", p["typical"] * 14, 0, "Opening stock", ADMIN)

    # --- order timelines: busier over time, quieter at weekends ---
    days = list(range(DAYS, 6, -1))
    weights = [
        (1 + (DAYS - d) / DAYS) * (0.35 if (NOW - timedelta(days=d)).weekday() >= 5 else 1) for d in days
    ]
    moments = [
        (NOW - timedelta(days=d)).replace(hour=rng.randint(6, 16), minute=rng.randint(0, 59))
        for d in rng.choices(days, weights, k=ORDERS - 15)
    ]
    # The last week is written out so that every status is always represented.
    recent = ["pending"] * 4 + ["confirmed"] * 3 + ["processing"] * 3 + ["shipped"] * 3 + ["delivered"] * 2
    age = {"pending": (1, 20), "confirmed": (14, 40), "processing": (30, 60), "shipped": (60, 100),
           "delivered": (110, 140)}  # fmt: skip
    planned = [(m, "cancelled" if rng.random() < 0.09 else "delivered") for m in moments]
    planned += [(NOW - timedelta(hours=rng.uniform(*age[s]), minutes=rng.randint(0, 59)), s) for s in recent]
    planned.sort(key=lambda x: x[0])

    active_customers = [c for c in customer_info if c[4]]
    customer_weights = [ORDER_WEIGHT[c[2]] * rng.uniform(0.6, 1.6) for c in active_customers]
    popularity = [rng.uniform(0.4, 2.0) for _ in product_info]
    counter = itertools.count()
    events: list = []
    orders = []
    for i, (created, final) in enumerate(planned):
        created = created.replace(microsecond=0)
        cid, company, kind, address, _ = rng.choices(active_customers, customer_weights)[0]
        chosen = {}
        while len(chosen) < rng.randint(2, 7):
            p = rng.choices(product_info, popularity)[0]
            chosen[p["id"]] = max(1, round(p["typical"] * QUANTITY_FACTOR[kind] * rng.uniform(0.4, 1.4)))
        order = {
            "id": uid("order", i), "number": f"SF-{FIRST_NUMBER + i}", "customer": cid, "company": company,
            "address": address, "final": final, "created": created, "items": chosen, "steps": [],
        }  # fmt: skip
        orders.append(order)
        path = ["pending", "confirmed", "processing", "shipped", "delivered"]
        if final == "cancelled":
            path = path[: rng.randint(1, 3)] + ["cancelled"]
        else:
            path = path[: path.index(final) + 1]
        gaps = {"confirmed": (1, 8), "processing": (4, 14), "shipped": (6, 24), "delivered": (5, 40),
                "cancelled": (1, 10)}  # fmt: skip
        at = created
        for step in path:
            if step != "pending":
                later = at + timedelta(hours=rng.uniform(*gaps[step]))
                # Never in the future, and always after the previous step.
                at = min(later, at + (NOW - at) * 0.8).replace(microsecond=0)
            heapq.heappush(events, (at, next(counter), step, order))

    restocking = set()
    while events:
        at, _, step, order = heapq.heappop(events)
        if step == "restock":
            pid = order
            restocking.discard(pid)
            move(at, pid, "receipt", by_id[pid]["typical"] * 12, 0, "Supplier delivery", WAREHOUSE)
            continue
        actor = SALES if step in ("pending", "confirmed", "cancelled") else WAREHOUSE
        previous = order["steps"][-1][0] if order["steps"] else None
        order["steps"].append((step, at, actor))
        for pid, quantity in order["items"].items():
            if step == "pending":
                if available[pid] < quantity:
                    move(at, pid, "receipt", by_id[pid]["typical"] * 12, 0, "Express delivery", WAREHOUSE)
                move(at, pid, "reservation", -quantity, quantity, "Reserved for order", actor, order)
                if available[pid] <= reorder[pid] and pid not in restocking:
                    due = at + timedelta(days=rng.uniform(1, 3))
                    if due < NOW - timedelta(days=1):
                        restocking.add(pid)
                        heapq.heappush(events, (due, next(counter), "restock", pid))
            elif step == "shipped":
                move(at, pid, "shipment", 0, -quantity, "Order shipped", actor, order)
            elif step == "cancelled":
                move(at, pid, "release", quantity, -quantity, "Order cancelled", actor, order)
        if step == "pending":
            order_audit.append(
                audit(at, actor, "order.created", "order", order["id"],
                      f"Created order {order['number']} for {order['company']}")
            )  # fmt: skip
        else:
            action = "order.cancelled" if step == "cancelled" else "order.status_changed"
            order_audit.append(
                audit(at, actor, action, "order", order["id"],
                      f"Order {order['number']}: {previous} to {step}", {"from": previous, "to": step})
            )  # fmt: skip

    # A few stock counts give the alerts something real to show.
    findings = [
        ("Butter Croissants", 0, "Freezer failure, batch discarded"),
        ("Hass Avocados", 0, "Quality check: overripe, discarded"),
        ("Whole Milk", 9, "Short-dated stock donated"), ("Prawns, Peeled", 6, "Stock count correction"),
        ("Nitrile Gloves", 14, "Damaged in storage"), ("Basmati Rice", 11, "Water damage"),
        ("Free-Range Eggs", 17, "Breakage"),
    ]  # fmt: skip
    names = {p["name"]: p for p in product_info}
    for n, (name, target, reason) in enumerate(findings):
        p = names[name]
        delta = target - available[p["id"]]
        if delta >= 0:
            continue
        at = NOW - timedelta(minutes=50 - n * 5)
        move(at, p["id"], "adjustment", delta, 0, reason, WAREHOUSE)
        inventory_audit.append(
            audit(at, WAREHOUSE, "inventory.adjusted", "product", p["id"], f"{delta:+d} {name} ({p['sku']})",
                  {"kind": "adjustment", "quantity": delta, "reason": reason})
        )  # fmt: skip

    last_move = {m[1]: m[-1] for m in movements}
    inventory = [
        (p["id"], available[p["id"]], reserved[p["id"]], reorder[p["id"]], last_move[p["id"]])
        for p in product_info
    ]

    order_rows, item_rows, history, tasks, reservations, reservation_items = [], [], [], [], [], []
    for order in orders:
        lines = [(by_id[pid], q, money(by_id[pid]["price"] * q)) for pid, q in order["items"].items()]
        subtotal = sum((line[2] for line in lines), Decimal("0.00"))
        tax = money(subtotal * TAX_RATE)
        final, last = order["final"], order["steps"][-1][1]
        old = order["created"] < NOW - timedelta(days=21)
        if final == "delivered":
            payment = "refunded" if rng.random() < 0.02 else "paid" if old or rng.random() < 0.6 else "unpaid"
        else:
            payment = "paid" if final in ("shipped", "processing") and rng.random() < 0.4 else "unpaid"
        order_rows.append(
            (order["id"], order["number"], order["customer"], order["company"], order["address"], final,
             payment, subtotal, tax, subtotal + tax, "", SALES[0], SALES[1], order["created"], last)
        )  # fmt: skip
        for p, quantity, total in lines:
            item_rows.append(
                (uid("item", order["number"], p["sku"]), order["id"], p["id"], p["sku"], p["name"],
                 p["unit"], p["price"], quantity, total)
            )  # fmt: skip
        state, previous = "active", None
        for step, at, actor in order["steps"]:
            note = "Customer changed their plans" if step == "cancelled" else ""
            history.append(
                (uid("step", order["number"], step), order["id"], previous, step, note, actor[1], at)
            )
            previous = step
            if step in ("shipped", "cancelled"):
                action = "commit" if step == "shipped" else "release"
                state = "committed" if step == "shipped" else "released"
                tasks.append(
                    (
                        uid("task", order["number"]),
                        order["id"],
                        order["number"],
                        action,
                        actor[1],
                        1,
                        "",
                        at,
                        at,
                    )
                )
        rid = uid("reservation", order["number"])
        reservations.append((rid, order["id"], order["number"], state, order["created"], last))
        reservation_items += [(rid, pid, q) for pid, q in order["items"].items()]

    return {
        "identity": {
            "users": (["id", "email", "full_name", "password_hash", "role", "is_active", "created_at",
                       "updated_at"], users),
            "customers": (["id", "company_name", "contact_person", "email", "phone", "customer_type",
                           "is_active", "created_at", "updated_at"], customers),
            "customer_addresses": (["id", "customer_id", "kind", "line1", "city", "postal_code"], addresses),
            "audit_logs": (AUDIT_COLUMNS, identity_audit),
        },
        "inventory": {
            "categories": (["id", "name", "slug"], categories),
            "products": (["id", "sku", "name", "description", "category_id", "unit_price", "unit",
                          "is_active", "created_at", "updated_at"], products),
            "inventory": (["product_id", "available_quantity", "reserved_quantity", "reorder_level",
                           "updated_at"], inventory),
            "reservations": (["id", "order_id", "order_reference", "status", "created_at", "updated_at"],
                             reservations),
            "reservation_items": (["reservation_id", "product_id", "quantity"], reservation_items),
            "inventory_movements": (["id", "product_id", "movement_type", "available_delta",
                                     "reserved_delta", "available_after", "reserved_after", "reason",
                                     "order_id", "order_reference", "actor_name", "created_at"], movements),
            "audit_logs": (AUDIT_COLUMNS, inventory_audit),
        },
        "order": {
            "orders": (["id", "order_number", "customer_id", "customer_name", "delivery_address", "status",
                        "payment_status", "subtotal", "tax", "total", "notes", "created_by",
                        "created_by_name", "created_at", "updated_at"], order_rows),
            "order_items": (["id", "order_id", "product_id", "sku", "product_name", "unit", "unit_price",
                             "quantity", "line_total"], item_rows),
            "order_status_changes": (["id", "order_id", "from_status", "to_status", "note", "actor_name",
                                      "created_at"], history),
            "stock_tasks": (["id", "order_id", "order_number", "action", "actor_name", "attempts",
                             "last_error", "created_at", "completed_at"], tasks),
            "audit_logs": (AUDIT_COLUMNS, order_audit),
        },
    }  # fmt: skip


async def verify(connections: dict[str, asyncpg.Connection]) -> None:
    """The seeded data must satisfy the same invariants as data created through the API."""
    broken = await connections["inventory"].fetchval(
        """
        SELECT count(*) FROM inventory i
        JOIN (SELECT product_id, sum(available_delta) a, sum(reserved_delta) r
              FROM inventory_movements GROUP BY product_id) m USING (product_id)
        LEFT JOIN (SELECT product_id, sum(quantity) q FROM reservation_items ri
                   JOIN reservations r ON r.id = ri.reservation_id AND r.status = 'active'
                   GROUP BY product_id) h USING (product_id)
        WHERE i.available_quantity <> m.a OR i.reserved_quantity <> m.r
           OR i.reserved_quantity <> COALESCE(h.q, 0)
        """
    )
    held = await connections["inventory"].fetch("SELECT order_id FROM reservations WHERE status = 'active'")
    open_orders = await connections["order"].fetch(
        "SELECT id FROM orders WHERE status IN ('pending', 'confirmed', 'processing')"
    )
    if broken or {r[0] for r in held} != {r[0] for r in open_orders}:
        raise SystemExit("Seed data is inconsistent. This is a bug in seed.py.")


async def main() -> None:
    empty = "--empty" in sys.argv
    reset = empty or "--reset" in sys.argv
    connections = {}
    for service in ("identity", "inventory", "order"):
        url = os.environ[f"{service.upper()}_DATABASE_URL"].replace("+asyncpg", "")
        connections[service] = await asyncpg.connect(url)
    try:
        if not reset and await connections["identity"].fetchval("SELECT count(*) FROM users"):
            return
        data = build()
        if empty:
            data = {
                s: {t: v for t, v in tables.items() if t in KEPT_WHEN_EMPTY} for s, tables in data.items()
            }
        for service, connection in connections.items():
            async with connection.transaction():
                tables = await connection.fetch(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename <> 'alembic_version'"
                )
                names = ", ".join(f'"{t[0]}"' for t in tables)
                await connection.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")
                for table, (columns, rows) in data[service].items():
                    await connection.copy_records_to_table(table, records=rows, columns=columns)
                if service == "order":
                    await connection.execute(
                        "SELECT setval('order_number_seq', $1)", FIRST_NUMBER - 1 + (0 if empty else ORDERS)
                    )
            await connection.execute("ANALYZE")
        await verify(connections)
        if empty:
            print("> The tables are empty now, except the three accounts and the product categories")
            return
        counts = {t: len(rows) for tables in data.values() for t, (_, rows) in tables.items()}
        shown = ("users", "customers", "products", "orders", "inventory_movements")
        print("> Demo data loaded: " + ", ".join(f"{counts[t]} {t.replace('_', ' ')}" for t in shown))
    finally:
        for connection in connections.values():
            await connection.close()


asyncio.run(main())
