"""Measures what indexes do, with EXPLAIN ANALYZE on 200,000 generated orders.

    python scripts/perf/explain.py        (SupplyFlow must be running, or PostgreSQL started)

Works in its own database, supplyflow_perf, which is dropped at the end. Prints Markdown; the
numbers in docs/PERFORMANCE.md came from this script."""

import asyncio
import json
import os
import platform
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import dev  # noqa: E402

if Path(sys.executable).resolve() != dev.VENV_PYTHON.resolve():
    sys.exit(subprocess.run([str(dev.VENV_PYTHON), *sys.argv]).returncode)

import asyncpg  # noqa: E402

ORDERS = 200_000
RUNS = 7

FILL = [
    """
    INSERT INTO orders (id, order_number, customer_id, customer_name, delivery_address, status,
                        payment_status, subtotal, tax, total, notes, created_by, created_by_name,
                        created_at, updated_at)
    SELECT gen_random_uuid(), 'P-' || n, md5('customer' || (n * 7919 % 2000))::uuid,
           'Customer ' || (n * 7919 % 2000), 'Somewhere 1',
           -- As in real life, nearly all orders are finished; only the newest 1% are open.
           CASE WHEN n > $1 * 0.99 THEN (ARRAY['pending','confirmed','processing','shipped'])[1 + n % 4]
                WHEN n % 20 = 0 THEN 'cancelled' ELSE 'delivered' END,
           CASE WHEN n > $1 * 0.99 THEN 'unpaid' ELSE 'paid' END,
           s, round(s * 0.08, 2), s + round(s * 0.08, 2), '', gen_random_uuid(), 'Perf',
           t, t
    FROM (SELECT n, (50 + (n * 31 % 90000) / 100.0)::numeric(14,2) AS s,
                 now() - (($1 - n) * interval '4 minutes') AS t
          FROM generate_series(1, $1::int) AS n) AS g
    """,
    """
    INSERT INTO order_items (id, order_id, product_id, sku, product_name, unit, unit_price, quantity, line_total)
    SELECT gen_random_uuid(), o.id, md5('p' || k || o.order_number)::uuid, 'SKU', 'Product', 'box', 5, k, 5 * k
    FROM orders o CROSS JOIN generate_series(1, 3) AS k
    """,
]

CASES = [
    (
        "One customer's latest orders",
        "ix_orders_customer_created",
        "SELECT * FROM orders WHERE customer_id = md5('customer42')::uuid ORDER BY created_at DESC LIMIT 20",
    ),
    (
        "Oldest pending orders",
        "ix_orders_status_created",
        "SELECT * FROM orders WHERE status = 'pending' ORDER BY created_at LIMIT 20",
    ),
    (
        "All delivered orders, summed (95% of the table)",
        "ix_orders_status_created",
        "SELECT count(*), sum(total) FROM orders WHERE status = 'delivered'",
    ),
    (
        "The items of one order",
        "uq_order_items_order_id_product_id",
        "SELECT * FROM order_items WHERE order_id = (SELECT id FROM orders WHERE order_number = 'P-100000')",
    ),
]


async def measure(connection, sql: str) -> tuple[float, dict]:
    """Median of several runs. The first run only warms the cache and is discarded."""
    times, plan = [], {}
    for run in range(RUNS + 1):
        rows = await connection.fetchval(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {sql}")
        plan = json.loads(rows)[0]
        if run:
            times.append(plan["Execution Time"])
    return statistics.median(times), plan["Plan"]


def nodes(plan: dict) -> list[str]:
    name = plan["Node Type"] + (f" ({plan['Index Name']})" if "Index Name" in plan else "")
    return [name, *(n for child in plan.get("Plans", []) for n in nodes(child))]


async def main() -> None:
    env = dev.load_env()
    admin = {
        "host": "127.0.0.1",
        "port": int(env["POSTGRES_PORT"]),
        "user": "postgres",
        "password": env["POSTGRES_ADMIN_PASSWORD"],
    }
    server = await asyncpg.connect(**admin, database="postgres")
    await server.execute("DROP DATABASE IF EXISTS supplyflow_perf")
    await server.execute("CREATE DATABASE supplyflow_perf")
    try:
        url = f"postgresql+asyncpg://postgres:{admin['password']}@127.0.0.1:{admin['port']}/supplyflow_perf"
        subprocess.run(  # noqa: ASYNC221  (nothing else runs on this loop)
            [str(dev.VENV_PYTHON), "-m", "alembic", "upgrade", "head"],
            cwd=ROOT / "services" / "order-service",
            env={**os.environ, "DATABASE_URL": url},
            check=True,
        )
        connection = await asyncpg.connect(**admin, database="supplyflow_perf")
        await connection.execute(FILL[0].replace("$1", str(ORDERS)))
        await connection.execute(FILL[1])
        await connection.execute("VACUUM ANALYZE")

        version = (await connection.fetchval("SHOW server_version")).split()[0]
        print(
            f"PostgreSQL {version} on {platform.system()} {platform.release()}, {os.cpu_count()} logical CPUs."
        )
        print(f"{ORDERS:,} orders, {ORDERS * 3:,} order items. Median of {RUNS} warm runs.\n")
        print("| Query | Without the index | With the index | Plan without | Plan with |")
        print("|---|---:|---:|---|---|")
        for title, index, sql in CASES:
            after, plan_after = await measure(connection, sql)
            # DDL is transactional in PostgreSQL: drop, measure, then roll the drop back.
            transaction = connection.transaction()
            await transaction.start()
            if index.startswith("uq_"):
                await connection.execute(f"ALTER TABLE order_items DROP CONSTRAINT {index}")
            else:
                await connection.execute(f"DROP INDEX {index}")
            before, plan_before = await measure(connection, sql)
            await transaction.rollback()
            print(
                f"| {title} | {before:.2f} ms | {after:.2f} ms "
                f"| {' > '.join(nodes(plan_before))} | {' > '.join(nodes(plan_after))} |"
            )
        sizes = await connection.fetch(
            "SELECT indexrelname, pg_size_pretty(pg_relation_size(indexrelid)) size FROM pg_stat_user_indexes "
            "WHERE relname = 'orders' ORDER BY 1"
        )
        table = await connection.fetchval("SELECT pg_size_pretty(pg_relation_size('orders'))")
        print(f"\nStorage: orders table {table}; " + ", ".join(f"{r[0]} {r[1]}" for r in sizes))
        print("\nFull plan with the index, first query:\n\n```")
        for row in await connection.fetch(f"EXPLAIN (ANALYZE, BUFFERS) {CASES[0][2]}"):
            print(row[0])
        print("```")
        await connection.close()
    finally:
        await server.execute("DROP DATABASE IF EXISTS supplyflow_perf WITH (FORCE)")
        await server.close()


asyncio.run(main())
