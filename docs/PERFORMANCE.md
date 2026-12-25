# Performance

All numbers were measured on the development laptop: Intel Core i7-1165G7, 8 GB RAM (about 1.3 GB free), Windows 11, PostgreSQL 17.10. Run the commands yourself; your numbers will differ.

## What an index does

`python scripts/perf/explain.py` fills a temporary database with 200,000 orders and 600,000 items and measures each query with `EXPLAIN ANALYZE`, with and without one index. Median of 7 runs with the data already in memory.

| Query | Without | With | Index |
|---|---:|---:|---|
| One customer's latest 20 orders | 3.54 ms | 0.02 ms | `orders (customer_id, created_at)` |
| The 20 oldest pending orders | 27.92 ms | 0.01 ms | `orders (status, created_at)` |
| The items of one order | 49.29 ms | 0.02 ms | `order_items (order_id, product_id)` |
| Sum of all delivered orders | 54.48 ms | 54.65 ms | `orders (status, created_at)`, not used |

How to read this:

- **Items of one order** is the classic case. Without an index PostgreSQL reads all 600,000 rows (**Seq Scan**), even with parallel workers. With it, it goes straight to 3 rows (**Index Scan**).
- **The first two** are more subtle. Without their index PostgreSQL did not read the whole table: it walked the index on `created_at` and threw away rows that did not match. That is quick for a customer who orders often. It is slow for pending orders, because they are all at the new end and the query starts at the old end.
- **The last one did not get faster, and that is correct.** 95% of orders are delivered. Jumping back and forth between index and table for nearly every row costs more than reading the table once, so PostgreSQL ignores the index. An index helps when a query needs a *small part* of a table.

The price: the orders table takes 33 MB and its five indexes 39 MB. Every insert has to update all of them.

```
Limit  (cost=0.42..80.77 rows=20 width=135) (actual time=0.017..0.036 rows=20 loops=1)
  Buffers: shared hit=23
  ->  Index Scan Backward using ix_orders_customer_created on orders  (actual time=0.016..0.033 rows=20 loops=1)
        Index Cond: (customer_id = '01bcda64-aac6-f068-7e27-cf672d390d45'::uuid)
        Buffers: shared hit=23
Execution Time: 0.046 ms
```

`Index Cond` means the index found the rows. `Filter` would mean that rows were read and then thrown away. `Buffers: shared hit=23` counts 8 KB pages, a better measure of work than time, because it does not depend on how busy the computer is.

## Load test

30 simulated employees for 40 seconds, each waiting 0.5 to 1.5 seconds between actions, on demo data. Everything ran on the same laptop: Locust, Next.js as gateway, three services with one process each, and PostgreSQL. Cached endpoints used the in-process cache, not Redis.

| Request | Count | Average | P95 | Errors |
|---|---:|---:|---:|---:|
| Order list | 318 | 24 ms | 40 ms | 0 |
| Stock list | 242 | 26 ms | 41 ms | 0 |
| Product list (cached) | 280 | 22 ms | 31 ms | 0 |
| Sales report (cached) | 137 | 24 ms | 47 ms | 0 |
| **Place an order** | 65 | 148 ms | 180 ms | 0 |
| Sign in | 27 | 2,481 ms | 2,900 ms | 0 |

30 requests per second in total, 0 errors in 1,129 requests. This rate was set by the simulated thinking time. It is **not** the maximum the system can handle; that was not measured.

**Placing an order** costs more because it makes three calls to other services and several commits.

**Signing in** took 2.5 seconds because all 30 users signed in within three seconds. Argon2 is slow and memory-hungry on purpose, to make stolen password hashes expensive to crack. It runs in worker threads, so other requests keep going. If real sign-in peaks looked like this, the options are fewer parallel hashes or more identity instances, not a weaker hash.

To repeat it (SupplyFlow running, [uv](https://docs.astral.sh/uv/) installed, PowerShell):

```
$env:DEMO_PASSWORD = "SupplyFlow!2026"
uvx --from "locust==2.*" locust -f scripts/perf/locustfile.py --host http://127.0.0.1:3000 --headless -u 30 -r 10 -t 40s --reset-stats
python scripts/dev.py seed
```

## The four words

- **Latency:** how long one request takes. Look at P95, not only the average: 5% of requests are slower than P95, and averages hide them.
- **Throughput:** how many requests finish per second.
- **Concurrency:** how many are in progress at once. Roughly throughput × latency.
- **Scalability:** whether throughput grows when you add hardware.

## What keeps it fast

| Technique | Where |
|---|---|
| Joins and `selectinload` instead of one query per row (N+1) | `repositories.py` in each service |
| One lookup for all products of an order | [clients.py](../services/order-service/app/clients.py) |
| Aggregation in SQL; the browser gets finished numbers | [order repositories.py](../services/order-service/app/repositories.py) |
| Connection pools: 5 connections plus 5 extra per service | [db.py](../services/common/supplyflow_common/db.py) |
| Paging in the database, at most 100 rows | [pagination.py](../services/common/supplyflow_common/pagination.py) |
| Search waits until typing pauses | [form.tsx](../frontend/src/components/ui/form.tsx) |

Paging uses `OFFSET`, which gets slower on very late pages because skipped rows are still read. Keyset paging ("orders older than this one") would solve that, but could not jump to page 7.
