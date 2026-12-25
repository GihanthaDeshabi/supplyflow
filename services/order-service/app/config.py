from decimal import Decimal

from supplyflow_common.config import CommonSettings


class Settings(CommonSettings):
    service_name: str = "orders"
    identity_service_url: str
    inventory_service_url: str
    upstream_timeout_seconds: float = 3.0
    tax_rate: Decimal = Decimal("0.08")
    report_cache_seconds: int = 60
    # The recovery worker finishes work interrupted by crashes or outages. 0 disables it.
    recovery_interval_seconds: float = 15
    # Must exceed the longest possible create-order request (3 attempts x 3 s, plus backoff).
    recovery_stale_seconds: int = 60
