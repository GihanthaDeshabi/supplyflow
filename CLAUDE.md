# SupplyFlow

Order and inventory management: three FastAPI services (`services/`), a Next.js dashboard (`frontend/`), PostgreSQL. Overview in README.md, reasoning in docs/ARCHITECTURE.md.

## Commands

- `python scripts/dev.py start` (add `--dev` for hot reload), `stop`, `seed` (demo data), `clear` (empty tables), `db [table]` (show stored rows)
- `python scripts/dev.py test [pytest args]` for the backend, `python scripts/dev.py e2e` for the browser (app must be running)
- `.venv/Scripts/ruff check . && .venv/Scripts/ruff format .` (Linux: `.venv/bin/ruff`)
- In `frontend/`: `npm run lint`, `npm run typecheck`
- New migration, in a service folder with `DATABASE_URL` set: `python -m alembic revision --autogenerate -m "..."`

## Rules

- A service never reads another service's database. Use HTTP under `/internal/v1`.
- Business logic belongs in `services.py`, SQL in `repositories.py`. `common/` holds infrastructure only.
- Stock changes only through `_apply` in the inventory service: lock rows in product ID order, write a movement, commit once.
- Endpoints that other services call must be idempotent, because callers retry.
- Commit before calling another service. Never hold a transaction open during HTTP.
- Audit records go into the same transaction as the change. Invalidate caches after the commit.
- Money is `Decimal` in Python, `NUMERIC` in SQL and a string in JSON.
- A new public route must be added to both `gateway/nginx.conf` and `frontend/next.config.ts`.
- Colours come from the tokens in `frontend/src/app/globals.css`. Status is always icon plus word, never colour alone.
