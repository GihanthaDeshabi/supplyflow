"""Per-request context. A ContextVar follows the request through every await."""

from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
