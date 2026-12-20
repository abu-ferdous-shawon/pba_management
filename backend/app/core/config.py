"""Application settings, loaded from environment variables (prefix ``PBA_``)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Dev-only placeholder; Settings refuses to start in prod with it (tested).
_INSECURE_DEFAULT_SECRET = "dev-only-insecure-secret-key-change-me-0123456789"  # noqa: S105  # nosec B105


class Settings(BaseSettings):
    """All runtime configuration. Secrets only ever come from the environment."""

    model_config = SettingsConfigDict(env_prefix="PBA_", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://postgres@127.0.0.1:5433/pba_dev"
    db_pool_size: int = 10
    db_max_overflow: int = 5
    redis_url: str = "redis://127.0.0.1:6380/0"

    secret_key: SecretStr = SecretStr(_INSECURE_DEFAULT_SECRET)

    # Cookies / sessions
    cookie_name: str = "pba_session"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict"] = "lax"
    allowed_origins: list[str] = ["http://localhost:5173"]
    session_idle_minutes: int = 480
    session_absolute_minutes: int = 1440
    session_touch_seconds: int = 60

    # Login lockout: after `threshold` consecutive failures the account is locked for
    # base * 2^(failures - threshold) seconds, capped at `lockout_max_seconds`.
    lockout_threshold: int = 5
    lockout_base_seconds: int = 30
    lockout_max_seconds: int = 900

    # Passwords (argon2id)
    password_min_length: int = 10
    argon2_time_cost: int = 3
    argon2_memory_kib: int = 65536
    argon2_parallelism: int = 2

    # Set true only when the API is reachable exclusively through the trusted nginx proxy.
    trust_proxy_headers: bool = False

    timezone: str = "Asia/Dhaka"

    @model_validator(mode="after")
    def _validate_production(self) -> Settings:
        if self.env != "prod":
            return self
        problems: list[str] = []
        secret = self.secret_key.get_secret_value()
        if secret == _INSECURE_DEFAULT_SECRET or len(secret) < 32:
            problems.append("PBA_SECRET_KEY must be set to a random value of 32+ characters")
        if not self.cookie_secure:
            problems.append("PBA_COOKIE_SECURE must be true in production")
        if any(o == "*" or not o.startswith("https://") for o in self.allowed_origins):
            problems.append("PBA_ALLOWED_ORIGINS must list explicit https:// origins only")
        if problems:
            raise ValueError("; ".join(problems))
        return self

    @property
    def docs_enabled(self) -> bool:
        """OpenAPI docs are exposed in development only."""
        return self.env == "dev"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()
