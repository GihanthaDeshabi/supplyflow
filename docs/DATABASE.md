# Database

Money is `NUMERIC`, never floating point. Times are `timestamptz` in UTC. Keys are UUIDs, so services can create IDs without asking each other. The schema is created by Alembic migrations in each service's `migrations/` folder.

## Identity

```mermaid
erDiagram
    users {
        uuid id PK
        varchar email UK
        varchar password_hash
        varchar role "admin, sales, warehouse"
        boolean is_active
    }
    customers ||--|{ customer_addresses : has
    customers {
        uuid id PK
        int number UK "shown as CUS-0001"
        varchar company_name
        varchar contact_person
        varchar email UK
        varchar customer_type
        boolean is_active
    }
    customer_addresses {
        uuid id PK
        uuid customer_id FK
        varchar kind "billing, delivery"
        varchar line1
        varchar city
        varchar postal_code
    }
```

## Inventory

```mermaid
erDiagram
    categories ||--o{ products : groups
    products ||--|| inventory : "is stocked as"
    products ||--o{ inventory_movements : "changes through"
    reservations ||--|{ reservation_items : contains
    products ||--o{ reservation_items : "is held by"
    products {
        uuid id PK
        varchar sku UK
        varchar name
        uuid category_id FK
        numeric unit_price "above 0"
        varchar unit
    }
    inventory {
        uuid product_id PK, FK
        int available_quantity "never below 0"
        int reserved_quantity "never below 0"
        int reorder_level
    }
    reservations {
        uuid id PK
        uuid order_id UK "idempotency key"
        varchar status "active, released, committed"
    }
    reservation_items {
        uuid reservation_id PK, FK
        uuid product_id PK, FK
        int quantity
    }
    inventory_movements {
        uuid id PK
        uuid product_id FK
        varchar movement_type
        int available_delta
        int reserved_delta
        varchar reason
        uuid order_id
    }
```

## Orders

```mermaid
erDiagram
    orders ||--|{ order_items : contains
    orders ||--|{ order_status_changes : "went through"
    orders ||--o{ stock_tasks : "has to report"
    orders {
        uuid id PK
        varchar order_number UK
        uuid customer_id "no foreign key"
        varchar customer_name "copy"
        varchar status
        varchar payment_status
        numeric subtotal
        numeric tax
        numeric total "subtotal + tax"
    }
    order_items {
        uuid id PK
        uuid order_id FK
        uuid product_id "no foreign key"
        varchar sku "copy"
        varchar product_name "copy"
        numeric unit_price "copy"
        int quantity
        numeric line_total
    }
    order_attempts {
        uuid id PK
        varchar idempotency_key "unique per user"
        uuid order_id UK
        varchar state
    }
    stock_tasks {
        uuid id PK
        uuid order_id FK
        varchar action "release, commit"
        timestamptz completed_at
    }
```

Every database also has an `audit_logs` table.

## Normalisation, and where it stops on purpose

The tables are in third normal form: addresses, items and categories have their own tables, and no fact is stored twice. Two exceptions are deliberate:

- **Orders copy names and prices.** An invoice from March must still show March's price. This is not duplication: "price today" and "price at the time of sale" are different facts.
- **`inventory` could be calculated** by adding up `inventory_movements`. It is stored because every order reads it and because a row is needed that can be locked. The seed script checks that both agree.

References to another service's data are plain UUIDs. A foreign key across databases is not possible; the service checks through the API instead.

## Indexes

Primary keys and unique constraints already create an index, for example for customer email, SKU and order number. Beyond that:

| Index | Serves |
|---|---|
| `orders (status, created_at)` | "Pending orders, oldest first" |
| `orders (customer_id, created_at)` | A customer's order history |
| `orders (created_at)` | The order list and report periods |
| `inventory_movements (product_id, created_at)` | A product's ledger |
| `stock_tasks (created_at) WHERE completed_at IS NULL` | The recovery worker. A partial index stays tiny because finished work is not in it |

Column order matters. `(status, created_at)` finds one status and reads it already sorted; `(created_at, status)` could not. That is also why there is no separate index on `status`.

Text search uses `ILIKE '%term%'`, which a normal index cannot help. For a few thousand customers a scan is fast enough. Beyond that, a `pg_trgm` GIN index would be the next step.

Measurements: [PERFORMANCE.md](PERFORMANCE.md)
