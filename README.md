# SupplyFlow

**Order and inventory management for a food distributor.** Three FastAPI services, PostgreSQL, Redis and a Next.js dashboard, built around one hard question: how do you keep stock correct when orders arrive at the same time and services fail halfway through?

![Overview](docs/images/overview.png)

| | |
|---|---|
| ![Order](docs/images/order.png) An order travels its route | ![Inventory](docs/images/inventory.png) Shelves show available, reserved and reorder level |
| ![Products](docs/images/products.png) Products as crate labels with real Code 39 barcodes | ![Dark mode](docs/images/overview-dark.png) Dark mode |

## What it does

- **Orders:** place, confirm, process, ship, deliver and cancel, as a list or a board. Prices are always calculated by the server.
- **Inventory:** available and reserved stock, reorder levels, and a ledger that explains every unit.
- **Customers and products:** search, filters, sorting, server-side paging, deactivation.
- **Reports:** revenue, best sellers, top customers and goods in and out, with CSV export.
- **Operations:** audit logs, live service health, three roles enforced by the backend, `Ctrl K` search.

## What is interesting inside

| Problem | Solution | Where |
|---|---|---|
| Two people order the last crate | Row locks taken in a fixed order, plus `CHECK (available_quantity >= 0)` | [inventory services.py](services/inventory-service/app/services.py) |
| A double click or a retry | Idempotency keys; the same key returns the same order | [order services.py](services/order-service/app/services.py) |
| Stock is reserved, then saving the order fails | A saga with compensation, whose state is stored before the first call | [order services.py](services/order-service/app/services.py) |
| Inventory is down while an order is cancelled | A transactional outbox and a recovery worker | [recovery.py](services/order-service/app/recovery.py) |
| "Release" overtakes a delayed "reserve" | The release leaves a marker that makes the late request fail | [inventory services.py](services/inventory-service/app/services.py) |

## Run it

You need [Python 3.12+](https://www.python.org/downloads/), [Node.js 20.9+](https://nodejs.org/) and [PostgreSQL 14+](https://www.postgresql.org/download/) installed. Docker is not needed.

```
python scripts/dev.py start
```

On Windows you can also double-click `start.bat`. The first start installs packages, creates the databases, loads demo data and builds the frontend, so it takes a few minutes. Then open **http://localhost:3000**.

| Account | Role |
|---|---|
| `admin@supplyflow.example` | Administrator: everything |
| `sales@supplyflow.example` | Sales: customers, orders, reports |
| `warehouse@supplyflow.example` | Warehouse: stock and fulfilment |

The password for all three is `DEMO_PASSWORD` in `.env` (by default `SupplyFlow!2026`).

Your existing PostgreSQL databases are not touched: SupplyFlow uses the installed programs to run its own small server on port 5440, with its files in `.local/`. To use your own server instead, see `.env.example`.

| Command | |
|---|---|
| `python scripts/dev.py start --dev` | Hot reload while you change code |
| `python scripts/dev.py stop` | Stop from another terminal (or press `Ctrl C`) |
| `python scripts/dev.py seed` | Delete everything and load the demo data again |
| `python scripts/dev.py clear` | Delete all data and start with empty tables, keeping the three accounts and the categories |
| `python scripts/dev.py db` | Show every PostgreSQL table and its row count; `db orders` shows the newest rows of one table |
| `python scripts/dev.py test` | Backend tests |
| `python scripts/dev.py e2e` | Browser tests, while the app is running |

API documentation with Swagger: [identity](http://localhost:8001/docs), [inventory](http://localhost:8002/docs), [orders](http://localhost:8003/docs). Get a token from `POST /api/v1/auth/token` and paste it under **Authorize**.

**Port already in use?** Set `WEB_PORT` in `.env`. **Something failed?** Look in `.local/logs/`.

### Look inside the database

Everything you do in the app is stored in PostgreSQL. To browse the tables in pgAdmin, start SupplyFlow, then choose **Register > Server** and enter host `127.0.0.1`, port `5440`, user `postgres` and the `POSTGRES_ADMIN_PASSWORD` from `.env`. The databases are `supplyflow_identity`, `supplyflow_inventory` and `supplyflow_order`.

### With Docker

```
cp .env.example .env      # then replace every "change-me"
docker compose up --build
```

Open http://localhost:8080 (change it with `GATEWAY_PORT`). This adds Redis and the nginx gateway.

## Architecture

```mermaid
flowchart LR
    B[Browser<br/>Next.js, React] --> G[Gateway]
    G --> I[Identity service<br/>users, customers]
    G --> S[Inventory service<br/>products, stock]
    G --> O[Order service<br/>orders, reports]
    O -- "customer lookup" --> I
    O -- "prices, reserve,<br/>release, commit" --> S
    I --> DI[(identity DB)]
    S --> DS[(inventory DB)]
    O --> DO[(order DB)]
    I & S & O -.-> R[(Redis)]
```

With Docker the gateway is nginx; without it, Next.js forwards the same list of routes.

**Stack:** Python, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, Redis, HTTPX, pytest · Next.js 16, React 19, TypeScript, Tailwind CSS 4, Radix UI, TanStack Query, React Hook Form, Zod, Recharts, Playwright · Docker Compose, nginx, GitHub Actions

## Documentation

- [Architecture](docs/ARCHITECTURE.md): the order workflow, failure cases, security, trade-offs
- [Database](docs/DATABASE.md): ER diagrams, constraints, indexes
- [Performance](docs/PERFORMANCE.md): measured `EXPLAIN ANALYZE` and load test results
- [Testing](docs/TESTING.md): test plan and how to run it
- [Interview guide](docs/INTERVIEW_GUIDE.md): the concepts, where they live in the code, 35 questions

## Known limitations

- The Docker setup and the GitHub Actions workflow have been written but not run yet, because the development laptop has no Docker. The workflow will build the images and run the browser tests against them on the first push.
- Without Docker, the cache lives in each service's memory instead of Redis.
- Deactivating a user ends access to the app and the identity service at once. A token that was already issued still works when sent directly to the inventory and order APIs, until it expires (8 hours at most).
- One currency, one tax rate and one warehouse. No payments are processed.
- Report days are UTC days.

All companies, people and data are fictional.
