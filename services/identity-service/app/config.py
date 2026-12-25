from supplyflow_common.config import CommonSettings


class Settings(CommonSettings):
    service_name: str = "identity"
    access_token_minutes: int = 480  # one working shift
    cookie_secure: bool = False  # set true behind HTTPS
    login_max_failures: int = 5
    login_max_failures_per_ip: int = 30
    login_window_seconds: int = 300
