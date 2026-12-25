"""Builds a FastAPI app with everything the three services have in common."""

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .cache import Cache
from .config import CommonSettings
from .db import build_engine, build_sessionmaker
from .errors import register_error_handlers
from .logging import configure_logging
from .middleware import install_middleware

Hook = Callable[[FastAPI], Awaitable[None]]


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """One session per request. Anything not explicitly committed is rolled back."""
    async with request.app.state.sessionmaker() as session:
        yield session


def get_cache(request: Request) -> Cache:
    return request.app.state.cache


def create_service_app(
    settings: CommonSettings,
    *,
    title: str,
    description: str,
    on_startup: Hook | None = None,
    on_shutdown: Hook | None = None,
) -> FastAPI:
    configure_logging(settings.service_name, settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = build_engine(settings)
        app.state.sessionmaker = build_sessionmaker(app.state.engine)
        app.state.cache = Cache(settings.redis_url, settings.service_name)
        if on_startup:
            await on_startup(app)
        yield
        if on_shutdown:
            await on_shutdown(app)
        await app.state.cache.close()
        await app.state.engine.dispose()

    app = FastAPI(title=title, description=description, version="1.0.0", lifespan=lifespan)
    app.state.settings = settings
    register_error_handlers(app)
    install_middleware(app, settings.service_name)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "X-SupplyFlow-Client", "Idempotency-Key"],
    )

    @app.get("/health/live", tags=["Health"])
    async def live() -> dict[str, str]:
        """The process is up. Checks nothing else, so a database outage never causes restarts."""
        return {"status": "ok", "service": settings.service_name}

    @app.get("/health/ready", tags=["Health"])
    async def ready(request: Request, response: Response) -> dict:
        """The service can do useful work: its database answers. The cache is optional."""
        start = time.perf_counter()
        try:
            async with request.app.state.sessionmaker() as session:
                await session.execute(text("SELECT 1"))
            database = "up"
        except Exception:
            database = "down"
        db_ms = round((time.perf_counter() - start) * 1000, 2)
        cache: Cache = request.app.state.cache
        cache_up = await cache.ping()
        if database == "down":
            response.status_code = 503
            status = "unavailable"
        else:
            status = "ok" if cache_up else "degraded"
        return {
            "status": status,
            "service": settings.service_name,
            "checks": {
                "database": {"status": database, "latency_ms": db_ms},
                "cache": {"status": "up" if cache_up else "down", "kind": cache.kind},
            },
        }

    return app
