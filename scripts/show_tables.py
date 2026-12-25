"""Shows what is stored in PostgreSQL. Read-only.

python scripts/dev.py db            every table with its number of rows
python scripts/dev.py db orders     the 10 newest rows of one table
"""

import asyncio
import os
import sys

import asyncpg

HIDDEN = {"password_hash"}
SERVICES = ("identity", "inventory", "order")


async def tables(connection: asyncpg.Connection) -> list[str]:
    rows = await connection.fetch(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
        "AND tablename <> 'alembic_version' ORDER BY tablename"
    )
    return [r[0] for r in rows]


async def newest_rows(connection: asyncpg.Connection, table: str) -> None:
    # `table` was matched against pg_tables, so it is a real name and not free text.
    columns = await connection.fetch(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = $1 ORDER BY ordinal_position",
        table,
    )
    names = [c[0] for c in columns if c[0] not in HIDDEN]
    order = next((c for c in ("created_at", "changed_at", "updated_at") if c in names), None)
    chosen = ", ".join(f'"{n}"' for n in names)
    sort = f' ORDER BY "{order}" DESC' if order else ""
    rows = await connection.fetch(f'SELECT {chosen} FROM "{table}"{sort} LIMIT 10')  # noqa: S608
    if not rows:
        print("  (no rows)")
    for number, row in enumerate(rows, 1):
        print(f"\n  --- row {number} ---")
        for name, value in row.items():
            print(f"  {name:<22} {value}")


async def main() -> None:
    wanted = sys.argv[1] if len(sys.argv) > 1 else None
    found = False
    for service in SERVICES:
        url = os.environ[f"{service.upper()}_DATABASE_URL"].replace("+asyncpg", "")
        connection = await asyncpg.connect(url, server_settings={"default_transaction_read_only": "on"})
        try:
            names = await tables(connection)
            if wanted is None:
                print(f"\nDatabase supplyflow_{service}")
                for name in names:
                    count = await connection.fetchval(f'SELECT count(*) FROM "{name}"')  # noqa: S608
                    print(f"  {name:<22} {count:>6} rows")
            elif wanted in names:
                found = True
                print(f"\nsupplyflow_{service}.{wanted}, newest first")
                await newest_rows(connection, wanted)
        finally:
            await connection.close()
    if wanted and not found:
        raise SystemExit(f"There is no table '{wanted}'. Run `python scripts/dev.py db` to see the names.")
    if not wanted:
        print("\nOpen them in pgAdmin: host 127.0.0.1, user postgres, port " + os.environ["POSTGRES_PORT"])
        print("The password is POSTGRES_ADMIN_PASSWORD in the .env file.")


asyncio.run(main())
