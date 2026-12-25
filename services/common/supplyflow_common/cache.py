"""Redis cache with versioned namespaces, plus the counters used for rate limiting.

Invalidation: each namespace ("catalog", "reports") has a version number that is part of every
key. Bumping the version makes all old entries unreachable in O(1); they then expire by TTL.

The cache is an optimisation. If Redis is down, reads miss and requests still succeed.
"""

import contextlib
import hashlib
import json
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi.encoders import jsonable_encoder
from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class MemoryBackend:
    """Tiny in-process stand-in for the Redis commands we use (local development only)."""

    MAX_KEYS = 5000

    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float | None]] = {}

    async def get(self, key: str) -> str | None:
        value, expires = self._data.get(key, (None, None))
        if expires is not None and expires < time.monotonic():
            self._data.pop(key, None)
            return None
        return value

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        if len(self._data) >= self.MAX_KEYS:
            now = time.monotonic()
            self._data = {k: v for k, v in self._data.items() if v[1] is None or v[1] > now}
        self._data[key] = (value, time.monotonic() + ex if ex else None)

    async def incr(self, key: str) -> int:
        value = int(await self.get(key) or 0) + 1
        expires = self._data.get(key, ("", None))[1]
        self._data[key] = (str(value), expires)
        return value

    async def expire(self, key: str, seconds: int) -> None:
        if key in self._data:
            self._data[key] = (self._data[key][0], time.monotonic() + seconds)

    async def delete(self, key: str) -> None:
        self._data.pop(key, None)

    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        self._data.clear()


class Cache:
    def __init__(self, url: str, prefix: str, backend: Any = None) -> None:
        self.kind = "redis" if (url or backend is not None) else "in-process"
        self.prefix = prefix
        if backend is not None:
            self.client = backend
        elif url:
            self.client = Redis.from_url(
                url, decode_responses=True, socket_timeout=0.5, socket_connect_timeout=0.5
            )
        else:
            self.client = MemoryBackend()

    async def get_or_set(
        self, namespace: str, params: Any, ttl: int, load: Callable[[], Awaitable[Any]]
    ) -> Any:
        """Cache-aside read. The version is read BEFORE loading, so a write that lands while we
        query stores our now-stale result under a version nobody reads any more."""
        key = None
        try:
            version = await self.client.get(f"{self.prefix}:{namespace}:version") or "0"
            raw = json.dumps(jsonable_encoder(params), sort_keys=True)
            digest = hashlib.sha256(raw.encode()).hexdigest()[:24]
            key = f"{self.prefix}:{namespace}:v{version}:{digest}"
            cached = await self.client.get(key)
            if cached is not None:
                return json.loads(cached)
        except RedisError as exc:
            logger.warning("cache read failed", extra={"fields": {"reason": type(exc).__name__}})
            key = None

        value = jsonable_encoder(await load())
        if key:
            try:
                await self.client.set(key, json.dumps(value), ex=ttl)
            except RedisError as exc:
                logger.warning("cache write failed", extra={"fields": {"reason": type(exc).__name__}})
        return value

    async def invalidate(self, namespace: str) -> None:
        """Call AFTER the database commit."""
        try:
            await self.client.incr(f"{self.prefix}:{namespace}:version")
        except RedisError as exc:
            # Entries are stale until their TTL ends, which is why TTLs are short.
            logger.warning("cache invalidation failed", extra={"fields": {"reason": type(exc).__name__}})

    async def count(self, key: str) -> int:
        try:
            return int(await self.client.get(f"{self.prefix}:{key}") or 0)
        except RedisError:
            return 0

    async def hit(self, key: str, window: int) -> int:
        """Fixed-window counter: the window starts with the first hit."""
        full = f"{self.prefix}:{key}"
        try:
            count = await self.client.incr(full)
            if count == 1:
                await self.client.expire(full, window)
            return count
        except RedisError:
            return 0

    async def clear(self, key: str) -> None:
        with contextlib.suppress(RedisError):
            await self.client.delete(f"{self.prefix}:{key}")

    async def ping(self) -> bool:
        try:
            return bool(await self.client.ping())
        except (RedisError, OSError):
            return False

    async def close(self) -> None:
        await self.client.aclose()
