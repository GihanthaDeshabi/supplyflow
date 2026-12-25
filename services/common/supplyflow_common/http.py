"""HTTP client for service-to-service calls: timeouts, bounded retries, request ID propagation."""

import asyncio
import logging
import random
from typing import Any

import httpx

from .context import request_id_var
from .errors import ServiceUnavailableError

logger = logging.getLogger(__name__)
_RETRYABLE_STATUS = {502, 503, 504}


class ServiceClient:
    """Only call endpoints that are safe to repeat with `retry=True`: reads, or writes that the
    receiver de-duplicates (our reservation endpoints are keyed by order ID)."""

    def __init__(
        self,
        name: str,
        base_url: str,
        internal_token: str,
        *,
        timeout: float = 3.0,
        attempts: int = 3,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.name = name
        self.attempts = attempts
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(timeout, connect=1.0),
            limits=httpx.Limits(max_connections=50, max_keepalive_connections=20),
            headers={"x-internal-token": internal_token},
            transport=transport,
        )

    async def request(
        self, method: str, path: str, *, json: Any = None, retry: bool = True
    ) -> httpx.Response:
        attempts = self.attempts if retry else 1
        for attempt in range(1, attempts + 1):
            reason = ""
            try:
                response = await self._client.request(
                    method, path, json=json, headers={"x-request-id": request_id_var.get()}
                )
                if response.status_code < 500:
                    return response
                reason = f"HTTP {response.status_code}"
                if response.status_code not in _RETRYABLE_STATUS:
                    break
            except httpx.TransportError as exc:
                reason = type(exc).__name__
            logger.warning(
                "inter-service call failed",
                extra={"fields": {"target": self.name, "path": path, "attempt": attempt, "reason": reason}},
            )
            if attempt < attempts:
                # Exponential backoff with jitter, so callers do not retry in lockstep.
                await asyncio.sleep(0.1 * 2 ** (attempt - 1) * (0.5 + random.random()))
        raise ServiceUnavailableError(
            f"The {self.name} service is not responding. Try again shortly.",
            code="upstream_unavailable",
            details={"service": self.name},
        )

    async def close(self) -> None:
        await self._client.aclose()
