"""Helpers shared by the test suites. Not imported by application code."""

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from sqlalchemy import text

from .auth import Principal, Role, create_access_token


def prepare_database(service_dir: Path) -> None:
    """Migrates the test database, so the tests also prove that the migrations work."""
    if not os.environ["DATABASE_URL"].endswith("_test"):
        raise RuntimeError("Refusing to run: DATABASE_URL must name a database that ends in _test")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=service_dir, check=True)


async def truncate_all(sessionmaker) -> None:
    async with sessionmaker() as session:
        rows = await session.execute(
            text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                "AND tablename <> 'alembic_version'"
            )
        )
        names = ", ".join(f'"{r[0]}"' for r in rows)
        await session.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
        await session.commit()


def bearer(settings, role: Role, *, minutes: int = 5) -> dict[str, str]:
    user = Principal(id=uuid4(), email=f"{role}@test.example", name=f"Test {role}", role=role)
    return {"Authorization": f"Bearer {create_access_token(user, settings, minutes)}"}
