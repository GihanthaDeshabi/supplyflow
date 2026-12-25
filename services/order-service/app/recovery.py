"""Finishes work that a crash or an outage interrupted.

Runs inside every instance of the service. Repeating a step is harmless because the inventory
endpoints are idempotent, so at-least-once delivery is enough."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from supplyflow_common.errors import ServiceUnavailableError

from . import repositories as repo
from .clients import InventoryClient
from .services import deliver_stock_task

logger = logging.getLogger(__name__)


async def recover_once(session: AsyncSession, inventory: InventoryClient, stale_seconds: int) -> dict:
    stale_before = datetime.now(UTC) - timedelta(seconds=stale_seconds)
    attempts = await repo.unfinished_attempts(session, stale_before)
    for attempt in attempts:
        # Claim first: a very slow request that wakes up now sees it may no longer save the order.
        attempt.state = "compensating"
    await session.commit()

    compensated = 0
    for attempt in attempts:
        try:
            await inventory.settle(attempt.order_id, "release", attempt.order_number, "System")
        except ServiceUnavailableError:
            continue
        attempt.state = "compensated"
        await session.commit()
        compensated += 1

    delivered = 0
    for task in await repo.pending_stock_tasks(session):
        delivered += await deliver_stock_task(session, inventory, task)
    return {"compensated": compensated, "delivered": delivered}


async def run_forever(app: FastAPI) -> None:
    settings = app.state.settings
    while True:
        await asyncio.sleep(settings.recovery_interval_seconds)
        try:
            async with app.state.sessionmaker() as session:
                result = await recover_once(session, app.state.inventory, settings.recovery_stale_seconds)
            if any(result.values()):
                logger.info("recovery finished work", extra={"fields": result})
        except Exception:
            logger.exception("recovery pass failed")
