# Architecture

## Three services, three databases

| Service | Owns | Port |
|---|---|---|
| Identity | users, sign-in, customers | 8001 |
| Inventory | categories, products, stock, reservations, stock ledger | 8002 |
| Order | orders, order workflow, sales reports | 8003 |

Each service has its own database and its own database login. A login cannot connect to another service's database, so the boundary is enforced by PostgreSQL and not only by discipline.

Inside a service the layers are the same everywhere:

```
app/api/            HTTP: parameters, status codes, who may call
app/services.py     business rules and transactions
app/repositories.py SQL
app/models.py       tables and constraints
app/schemas.py      request and response shapes
```

Rules without any I/O are pure functions ([domain.py](../services/order-service/app/domain.py), [stock.py](../services/inventory-service/app/stock.py)). [supplyflow_common](../services/common/supplyflow_common) holds infrastructure that all three need: logging, errors, JWT checks, the HTTP client, the cache. It contains no business logic, because shared business logic would tie the services together again.

## Creating an order

One database transaction cannot cover two services. Creating an order is therefore a **saga**: a series of local transactions with a way to undo them.

```mermaid
sequenceDiagram
    participant U as Browser
    participant O as Order service
    participant I as Inventory service
    U->>O: POST /orders (Idempotency-Key)
    O->>O: key seen before? return that order
    O->>I: look up prices (customer comes from identity)
    O->>O: calculate totals
    O->>O: COMMIT attempt = started
    O->>I: reserve stock (order ID)
    I->>I: lock rows, check, move available to reserved, COMMIT
    I-->>O: reserved
    O->>O: COMMIT order + attempt = completed
    O-->>U: 201 Created
```

The attempt is saved *before* inventory is called. If the process dies at any later point, there is a record of what was in progress.

### What happens when something fails

| Failure | Result |
|---|---|
| Not enough stock | Inventory reserves nothing. The attempt becomes `rejected`, the user sees which product is short |
| Inventory times out | It may or may not have reserved. The order service sends a release and answers 503 |
| The release fails too | The attempt stays `compensating`; the recovery worker retries every 15 seconds |
| Saving the order fails | The stock is released |
| The order service crashes after reserving | The attempt is still `started`. After 60 seconds recovery releases the stock |
| The request was only slow, not dead | It finds its attempt taken over by recovery and does not save the order |
| The release arrives before a delayed reserve | The release leaves a `released` marker, so the late reserve gets a 409 |
| The user clicks twice | The second request gets the same order, or "still being processed" |

### Shipping and cancelling

The new status and a `stock_tasks` row are committed together (a **transactional outbox**). The task is delivered to inventory immediately, and by the recovery worker if that fails. Until then the order page says that stock will catch up.

This is **eventual consistency**: for a short time the order says "cancelled" while the stock is still reserved. The delay is always on the safe side. Stock may look *less* available than it is, never more, so nothing can be oversold.

### What can still go wrong

- If inventory is down for hours, stock of cancelled orders stays reserved for hours. `stock_tasks` shows it, but nothing sends an alert.
- If inventory permanently refuses a task because of a bug, it is retried forever. A production system would park it after some attempts and notify someone.
- Seed data and manual SQL bypass all of this.

## Concurrency

Inventory locks the stock rows with `SELECT ... FOR UPDATE`, **always in product ID order**. Without a fixed order, two orders containing products A and B could each hold one row and wait for the other: a deadlock. If the code were ever wrong, `CHECK (available_quantity >= 0)` would still refuse to store negative stock.

Orders are locked the same way during a status change, so "ship" and "cancel" cannot both succeed.

## Calls between services

[http.py](../services/common/supplyflow_common/http.py): 3 second timeout, at most 3 attempts with growing random pauses, and only for calls that are safe to repeat. No database connection is held during a call. The request ID is passed along, so one user action can be followed through the logs of all services.

## Caching

The product list and sales reports are cached for up to 60 seconds. Every cache key contains a version number; a write increases the version, which makes all older entries unreachable at once. **Stock levels are never cached.** If Redis fails, requests go to the database.

## Security

| Risk (OWASP Top 10) | Measure |
|---|---|
| Broken access control | Roles checked in every endpoint. `/internal` needs a secret token and is not routed by the gateway |
| Cryptographic failures | Argon2id password hashes. Secrets come only from the environment, and services refuse to start without them |
| Injection | SQLAlchemy binds all parameters. `LIKE` wildcards are escaped. CSV cells cannot start a formula |
| Insecure design | Clients cannot send prices. State changes follow fixed rules |
| Misconfiguration | Security headers. Errors never contain stack traces |
| Authentication failures | 5 failed sign-ins per address and account in 5 minutes. Same answer for a wrong password and an unknown email |
| Logging failures | Audit records are written in the same transaction as the change. Passwords and tokens are never logged |

The browser session is a JWT in an **HttpOnly, SameSite=Lax cookie**, which scripts cannot read. Because browsers attach cookies automatically, writes also need an `X-SupplyFlow-Client` header; another website cannot send it without CORS permission. Behind HTTPS, set `COOKIE_SECURE=true`.

All services share one signing key (HS256). It is simple, but any service could issue tokens. With more teams, use RS256: only identity holds the private key.

## Why not a monolith?

Honestly: for a real company of this size, a **modular monolith would be the better start**. One database transaction would replace the saga, the outbox and the recovery worker.

| | Microservices | Modular monolith |
|---|---|---|
| Creating an order | Saga, compensation, idempotency | One transaction |
| Failure | Browsing products works while orders are down | All or nothing |
| Deployment and scaling | Each part alone | Everything together |
| Reports across data | Copies or API calls | A JOIN |
| Operations | More processes, logs and configuration | Simple |

Services pay off when several teams need to release independently or parts have very different load. They are used here to show that their costs are understood.
