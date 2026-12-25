"""Request ID, access log, metrics, security headers and the last-resort error handler."""

import logging
import re
import time
import uuid

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from .context import request_id_var
from .errors import error_response

logger = logging.getLogger("supplyflow.access")

REQUESTS = Counter("http_requests_total", "HTTP requests", ["service", "method", "route", "status"])
LATENCY = Histogram("http_request_duration_seconds", "Request duration", ["service", "route"])

_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def install_middleware(app: FastAPI, service: str) -> None:
    @app.middleware("http")
    async def _observe(request: Request, call_next) -> Response:
        # Accept a caller's ID only if it is well formed, so logs cannot be injected into.
        incoming = request.headers.get("x-request-id", "")
        request_id = incoming if _SAFE_REQUEST_ID.match(incoming) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        try:
            try:
                response = await call_next(request)
            except Exception:
                # Full detail goes to the log; the client gets a safe, generic message.
                logger.exception("Unhandled error")
                response = error_response(500, "internal_error", "Something went wrong on our side.")
            duration = time.perf_counter() - start
            route = getattr(request.scope.get("route"), "path", "unmatched")
            if not request.url.path.startswith(("/health", "/metrics")):
                logger.info(
                    "request",
                    extra={
                        "fields": {
                            "method": request.method,
                            "endpoint": request.url.path,
                            "status": response.status_code,
                            "duration_ms": round(duration * 1000, 2),
                        }
                    },
                )
            # Label by route template, not raw path, to keep metric cardinality bounded.
            REQUESTS.labels(service, request.method, route, response.status_code).inc()
            LATENCY.labels(service, route).observe(duration)

            response.headers["X-Request-ID"] = request_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "no-referrer"
            if request.url.path.startswith("/api/"):
                response.headers.setdefault("Cache-Control", "no-store")
            return response
        finally:
            request_id_var.reset(token)

    @app.get("/metrics", include_in_schema=False)
    async def _metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
