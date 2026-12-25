from supplyflow_common.config import CommonSettings


class Settings(CommonSettings):
    service_name: str = "inventory"
    catalog_cache_seconds: int = 60
