"""Shared fixtures.

Integration tests run against a REAL PostgreSQL and Redis:

* If ``PBA_TEST_DATABASE_URL`` / ``PBA_TEST_REDIS_URL`` are set they are used (CI service
  containers, or local servers).
* Otherwise testcontainers starts throw-away containers (needs a Docker daemon).
* If neither is possible the integration tests are skipped with a clear reason - never faked.

The schema is created by running the real Alembic migrations, so migrations are tested too.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text

from app.core.config import Settings
from app.core.permissions import Role
from app.core.security import hash_password
from app.main import create_app
from app.models.user import User

BACKEND_DIR = Path(__file__).resolve().parent.parent
PASSWORD = "Correct-Horse-9"
ORIGIN = "http://localhost:5173"


@dataclass(frozen=True)
class Infra:
    database_url: str
    redis_url: str


def _run_migrations(database_url: str) -> None:
    env = {**os.environ, "PBA_DATABASE_URL": database_url}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        check=True,
        capture_output=True,
    )


@pytest.fixture(scope="session")
def infra() -> Iterator[Infra]:
    """Real PostgreSQL + Redis, migrated to head."""
    db_url = os.environ.get("PBA_TEST_DATABASE_URL")
    redis_url = os.environ.get("PBA_TEST_REDIS_URL")
    if db_url and redis_url:
        _run_migrations(db_url)
        yield Infra(db_url, redis_url)
        return
    try:
        from testcontainers.postgres import PostgresContainer
        from testcontainers.redis import RedisContainer

        with (
            PostgresContainer("postgres:16-alpine", driver="asyncpg") as pg,
            RedisContainer("redis:7-alpine") as rd,
        ):
            url = pg.get_connection_url()
            _run_migrations(url)
            host, port = rd.get_container_host_ip(), rd.get_exposed_port(6379)
            yield Infra(url, f"redis://{host}:{port}/0")
    except Exception as exc:  # no Docker daemon, images unavailable, ...
        pytest.skip(
            "Integration tests need PostgreSQL+Redis: set PBA_TEST_DATABASE_URL and "
            f"PBA_TEST_REDIS_URL, or provide Docker for testcontainers ({type(exc).__name__})"
        )


class FakeClock:
    """Controllable clock so expiry and lockout are tested without sleeping."""

    def __init__(self) -> None:
        self.now = datetime.now(UTC).replace(microsecond=0)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture
def settings(infra: Infra) -> Settings:
    """Test settings: cheap argon2, short lockout, real database."""
    return Settings(
        env="test",
        database_url=infra.database_url,
        redis_url=infra.redis_url,
        secret_key="test-secret-key-0123456789-abcdefghijklmnop",  # type: ignore[arg-type]
        allowed_origins=[ORIGIN],
        argon2_time_cost=1,
        argon2_memory_kib=8192,
        argon2_parallelism=1,
        lockout_threshold=3,
        lockout_base_seconds=30,
        lockout_max_seconds=240,
        session_idle_minutes=60,
        session_absolute_minutes=600,
        session_touch_seconds=0,
        log_level="WARNING",
    )


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
async def app(settings: Settings, clock: FakeClock) -> AsyncIterator[FastAPI]:
    """A running app (lifespan active) on a clean users/sessions state."""
    application = create_app(settings)
    application.state.clock = clock
    async with application.router.lifespan_context(application):
        async with application.state.engine.begin() as conn:
            await conn.execute(text("TRUNCATE auth_sessions, users CASCADE"))
        await application.state.redis.flushdb()
        yield application


def make_client(app: FastAPI) -> httpx.AsyncClient:
    """A browser-like client with its own cookie jar."""
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with make_client(app) as c:
        yield c


@pytest.fixture
def new_client(app: FastAPI) -> Callable[[], httpx.AsyncClient]:
    """Factory for extra independent clients (second device, second user)."""
    return lambda: make_client(app)


@pytest.fixture
def create_user(app: FastAPI, settings: Settings) -> Callable[..., Awaitable[User]]:
    async def _create(
        username: str, role: Role = Role.CASHIER, password: str = PASSWORD, active: bool = True
    ) -> User:
        user = User(
            username=username,
            full_name=username.title(),
            role=role.value,
            password_hash=hash_password(password, settings),
            is_active=active,
        )
        async with app.state.sessionmaker() as session:
            session.add(user)
            await session.commit()
        return user

    return _create


async def login(c: httpx.AsyncClient, username: str, password: str = PASSWORD) -> dict[str, Any]:
    """Sign in and return the JSON body (includes the CSRF token)."""
    response = await c.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()
    return data


def csrf(data: dict[str, Any]) -> dict[str, str]:
    """Headers a browser SPA would send on state-changing requests."""
    return {"X-CSRF-Token": data["csrf_token"], "Origin": ORIGIN}
