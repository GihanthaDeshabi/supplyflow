"""Creates one database and one login role per service. Safe to run repeatedly.

A role can connect only to its own database, so PostgreSQL itself enforces that services never
read each other's tables."""

import asyncio
import os
import sys

import asyncpg

SERVICES = ("identity", "inventory", "order")


async def main(suffix: str) -> None:
    connection = await asyncpg.connect(
        host="127.0.0.1",
        port=int(os.environ["POSTGRES_PORT"]),
        user="postgres",
        password=os.environ["POSTGRES_ADMIN_PASSWORD"],
        database="postgres",
    )
    try:
        for service in SERVICES:
            role, database = f"supplyflow_{service}", f"supplyflow_{service}{suffix}"
            verb = (
                "ALTER"
                if await connection.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", role)
                else "CREATE"
            )
            # DDL cannot take bind parameters, so let PostgreSQL do the quoting.
            statement = await connection.fetchval(
                f"SELECT format('{verb} ROLE %I LOGIN PASSWORD %L', $1::text, $2::text)",
                role,
                os.environ[f"{service.upper()}_DB_PASSWORD"],
            )
            await connection.execute(statement)
            if not await connection.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", database):
                await connection.execute(f'CREATE DATABASE "{database}" OWNER "{role}"')
                await connection.execute(f'REVOKE CONNECT ON DATABASE "{database}" FROM PUBLIC')
                print(f"> Created database {database}")
    finally:
        await connection.close()


asyncio.run(main("_test" if "--test" in sys.argv else ""))
