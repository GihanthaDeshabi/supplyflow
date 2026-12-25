# Interview guide

How to use this: read a section, open the linked file, and explain it aloud in your own words. Interviewers notice quickly when someone recites an answer about code they have not read.

## Read the code in this order

1. [domain.py](../services/order-service/app/domain.py): the order rules. Short, no framework.
2. [stock.py](../services/inventory-service/app/stock.py): the stock arithmetic.
3. [inventory services.py](../services/inventory-service/app/services.py): `reserve`, `release`, `commit`. Locks and idempotency.
4. [order services.py](../services/order-service/app/services.py): `create`. The most important function in the project.
5. [recovery.py](../services/order-service/app/recovery.py): finishing interrupted work.
6. [test_orders_api.py](../services/order-service/tests/test_orders_api.py): the failure cases as readable stories.
7. [auth.py](../services/common/supplyflow_common/auth.py) and [http.py](../services/common/supplyflow_common/http.py).
8. Frontend: [api.ts](../frontend/src/lib/api.ts), [hooks.ts](../frontend/src/lib/hooks.ts), then [the new order page](../frontend/src/app/(app)/orders/new/page.tsx).

## The project in one minute

> SupplyFlow is an order and inventory system for a fictional food distributor. There are three FastAPI services, each with its own PostgreSQL database, and a Next.js frontend. The interesting part is creating an order: the order service has to reserve stock in another service, and there is no shared transaction. So I store the state of the workflow first, make the reservation idempotent, and undo it if something fails. A recovery worker finishes whatever a crash or an outage left behind. I tested overselling, duplicate requests and lost responses against a real database.

## Try it live

- **Swagger:** http://localhost:8003/docs. Send the same `POST /orders` twice with the same `Idempotency-Key`: first 201, then 200 with the same order.
- **Logs:** take the `X-Request-ID` from a response and search for it in `.local/logs/`. It appears in all three services.
- **Locks:** `python scripts/dev.py test -k oversell -v`
- **Indexes:** `python scripts/perf/explain.py`

---

## REST and APIs

**1. What makes this API RESTful?**
URLs name things (`/orders/{id}`), methods say what to do, status codes say what happened, and the server keeps no session between requests. `POST /orders/{id}/cancel` is a deliberate exception: cancelling needs a reason and has side effects, so it is an action rather than an edit of a field.
*[orders.py](../services/order-service/app/api/orders.py)*

**2. Which status codes do you use, and why?**
201 created. 401 "I do not know who you are", 403 "I know you, but you may not". 409 the request is fine but conflicts with the current state, such as too little stock. 422 the input is invalid. 429 too many attempts. 503 another service does not answer, try again. Every error has the same JSON shape, so the frontend needs one piece of code for all of them.
*[errors.py](../services/common/supplyflow_common/errors.py)*

**3. PUT or PATCH?**
PATCH, because clients send only the fields they change. `exclude_unset` tells "not sent" apart from "sent as null".
*[identity schemas.py](../services/identity-service/app/schemas.py)*

**4. What is idempotency? Where do you need it?**
Doing something twice has the same effect as doing it once. A client that gets a timeout cannot know whether the order was created. It sends the same `Idempotency-Key` again and receives the same order. The key is unique per user in the database, so even simultaneous requests cannot both win. If the key comes with different content, the answer is 422.
*`create` and `_replay` in [order services.py](../services/order-service/app/services.py)*

## Microservices

**5. Why microservices? Would you do it again?**
To learn and show the hard parts. For a real company of this size I would start with a modular monolith: one transaction would replace the saga, the outbox and the recovery worker. Services pay off when several teams must release independently or when parts have very different load.
*[ARCHITECTURE.md](ARCHITECTURE.md#why-not-a-monolith)*

**6. How did you choose the boundaries?**
By who owns the data and who changes it. Everything that must change in one transaction is inside one service: stock, reservations and the ledger belong together.

**7. Why does each service have its own database?**
If the order service read the stock table directly, nobody could change that table without breaking orders. The API is the contract instead. The price is that I cannot JOIN across services, which is why orders keep a copy of the customer name.

**8. How do the services talk, and what if one is down?**
HTTP with a 3 second timeout, up to 3 attempts, and growing random pauses so that callers do not all retry at the same moment. Retries happen only for calls that are safe to repeat. If it still fails, the user gets a clear 503. Browsing products still works while orders are down.
*[http.py](../services/common/supplyflow_common/http.py)*

**9. Would a message queue be better?**
For cancelling and shipping, yes: the `stock_tasks` table is already a small queue, and RabbitMQ or SQS could deliver it. For reserving stock I prefer HTTP, because the user is waiting for a yes or no.

## Transactions and consistency

**10. Explain ACID with an example from your code.**
*Atomic:* an order with three products reserves all or nothing. *Consistent:* `CHECK (available_quantity >= 0)` can never be violated. *Isolated:* row locks keep two orders from reading the same stock at the same time. *Durable:* once we answer 201, the order survives a power cut.

**11. How do you prevent overselling?**
`SELECT ... FOR UPDATE` locks the stock rows. A second order waits until the first commits and then sees the new number. The test sends 12 orders of 3 units at once against 10 in stock: exactly 3 succeed.
*`lock_stock` in [inventory repositories.py](../services/inventory-service/app/repositories.py)*

**12. Can that deadlock?**
It could, if order 1 locked A then B while order 2 locked B then A. All orders lock in product ID order, so nobody waits in a circle.

**13. Pessimistic or optimistic locking?**
Pessimistic here, because popular products are contested and a failed attempt would mean repeating work. With optimistic locking you read a version number and update only if it has not changed. That is better when conflicts are rare, for example two people editing a customer.

**14. Why not one transaction for the order and the stock?**
They are in different databases. Two-phase commit exists, but it holds locks while waiting for every participant, so one slow service blocks the others. I use a saga: local transactions plus a compensation.

**15. Walk me through a failure.**
Inventory reserves the stock, but the response is lost. The order service cannot know that. It marks the attempt `compensating`, sends a release, and answers 503. If the release fails as well, the recovery worker repeats it every 15 seconds. The user's retry with the same key works afterwards.
*`test_lost_reserve_response_is_compensated`, `test_compensation_is_finished_by_recovery`*

**16. What if the release arrives before the original reserve?**
This happens when the first request was only delayed. The release finds no reservation, so it stores a marker with status `released`. When the late reserve arrives, it is refused. Without the marker that stock would be blocked forever.
*`release` in [inventory services.py](../services/inventory-service/app/services.py)*

**17. What is eventual consistency here?**
After a cancellation during an outage, the order says "cancelled" while the stock is still reserved. Seconds later both agree. I made sure the delay is on the safe side: stock may look too low for a moment, never too high.

**18. What is a transactional outbox?**
I want to change the order *and* tell inventory. If I do one and crash, the other is lost. So the message is written to a table in the same transaction as the order, and sent afterwards. It may be sent twice, which is fine because the receiver is idempotent.
*`StockTask` in [order models.py](../services/order-service/app/models.py)*

## Databases

**19. What is normalisation? Did you break it?**
Every fact is stored once. Orders copy the product name and price, but that is a different fact: the price *at the time of sale*. If I only linked to the product, a price change would rewrite old invoices.
*[DATABASE.md](DATABASE.md#normalisation-and-where-it-stops-on-purpose)*

**20. How does an index work, and when does it not help?**
It is a sorted tree that points to rows, so PostgreSQL finds a few rows without reading the table. I measured it: the items of one order took 49 ms without the index and 0.02 ms with it, in a table of 600,000 rows. For a sum over 95% of all orders PostgreSQL ignored the index, because reading the whole table once is cheaper. Every index also makes writes slower and takes space.
*[PERFORMANCE.md](PERFORMANCE.md)*

**21. What do you look at in `EXPLAIN ANALYZE`?**
Seq Scan or Index Scan. Estimated rows against actual rows, because a big difference means outdated statistics. `Filter` with many removed rows, which suggests a missing index. And buffers, which count the work independently of how busy the machine is.

**22. Why does column order matter in a composite index?**
`(status, created_at)` is like a phone book sorted by last name, then first name. It is good for "pending orders, oldest first" and useless for "all orders from May" across every status. That query uses the index on `created_at`.

**23. What is the N+1 problem?**
Loading 20 stock rows and then the product of each one makes 21 queries. I use a join, or `selectinload`, which fetches all related rows with one more query.
*`_stock_query` in [inventory repositories.py](../services/inventory-service/app/repositories.py)*

**24. Why a connection pool?**
Opening a PostgreSQL connection takes several milliseconds and each one costs memory. The pool keeps a few open and lends them out. I also commit before calling another service, so that a slow neighbour cannot use up all connections.

## Security

**25. How does sign-in work?**
Argon2 checks the password. The server creates a signed JWT with the user's ID, role and expiry and puts it in an HttpOnly cookie. Every service checks the signature itself, so there is no call to the identity service on each request.
*[auth.py](../services/common/supplyflow_common/auth.py)*

**26. Why a cookie and not localStorage?**
Any script on the page can read localStorage, so one XSS bug would leak the token. Scripts cannot read an HttpOnly cookie. The new risk is CSRF, because browsers send cookies automatically. `SameSite=Lax` and a required custom header deal with that.

**27. What is the weakness of JWTs?**
You cannot take them back before they expire. The identity service checks the account on every request, so a deactivated administrator loses it at once. The other two services trust the token until it expires. Shorter tokens with refresh tokens, or a list of revoked users in Redis, would close that gap.

**28. How do you store passwords?**
With Argon2id: slow, memory-hungry and salted. My load test showed the price. When 30 people signed in within three seconds, it took about 2.5 seconds each.

## Caching, frontend and operations

**29. What do you cache, and how do you avoid stale data?**
The product list and sales reports, for up to 60 seconds. The cache key contains a version that grows with each write, so old entries are simply never read again. Stock is never cached, because people make promises based on it. If Redis is down, everything still works, just slower.
*[cache.py](../services/common/supplyflow_common/cache.py)*

**30. How is state organised in the frontend?**
Data from the server lives in TanStack Query. Filters live in the URL, so reload, back button and shared links work. Forms use React Hook Form with Zod. What is left is small enough for `useState`, so there is no Redux.
*[hooks.ts](../frontend/src/lib/hooks.ts)*

**31. How would you find a problem in production?**
Start with the health endpoints: `/health/live` says the process runs, `/health/ready` says the database answers. Then `/metrics` for error rates and slow routes. Then the JSON logs, searched by request ID, which is the same in all services.
*[middleware.py](../services/common/supplyflow_common/middleware.py)*

**32. Unit test or integration test?**
Unit tests for rules without I/O, such as all 36 status combinations. Integration tests for everything where the database *is* the logic: locks and unique constraints cannot be tested with a mock. In the order tests the neighbours are fake, because I need to make them fail at an exact moment.
*[TESTING.md](TESTING.md)*

**33. How do containers find each other in Docker Compose?**
Compose creates a network with DNS, so the order service calls `http://inventory:8000`. Only the gateway is published to the outside; the service ports are bound to `127.0.0.1` for Swagger.
*[docker-compose.yml](../docker-compose.yml)*

**34. What does your CI pipeline do?**
Lint, backend tests against a real PostgreSQL, type check and build. Only if all of that passes, it builds the Docker images, starts the whole system and runs the browser tests against it.
*[ci.yml](../.github/workflows/ci.yml)*

**35. How would you scale this?**
The services keep nothing important in memory, so I would first run several instances behind the gateway, with Redis for the shared cache and login limits. The recovery worker is ready for that: it uses `SKIP LOCKED` for unfinished attempts, and repeated deliveries are harmless. After that the database is the limit: a read replica for reports, and PgBouncer for connections. A single very popular product stays a bottleneck, because its row is locked for each order.

## Questions about weaknesses

Have an honest answer ready. These are true:

- "What would you improve first?" Alerts for stock tasks that keep failing, and shorter sessions with refresh tokens.
- "Did you deploy it?" No, it runs locally. Do not claim more than you did.
- "Did you use AI?" If you did, say so, and then show that you understand the code. Change something yourself before the interview, for example add a "returned" order status. It touches the rules, the database, the API, the tests and the interface, and it is a good story to tell.
