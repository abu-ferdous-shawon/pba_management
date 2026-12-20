"""Liveness and readiness probes (used by Docker, nginx and the load balancer)."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

router = APIRouter(prefix="/health", tags=["health"])

_CHECK_TIMEOUT_SECONDS = 2.0


@router.api_route("/live", methods=["GET", "HEAD"], include_in_schema=False)
async def live() -> dict[str, str]:
    """The process is up. Does not touch dependencies."""
    return {"status": "ok"}


@router.api_route("/ready", methods=["GET", "HEAD"], include_in_schema=False)
async def ready(request: Request) -> JSONResponse:
    """Ready only when both PostgreSQL and Redis answer."""
    checks: dict[str, str] = {}

    async def check_db() -> None:
        async with request.app.state.sessionmaker() as session:
            await session.execute(text("SELECT 1"))

    async def check_redis() -> None:
        await request.app.state.redis.ping()

    for name, probe in (("database", check_db), ("redis", check_redis)):
        try:
            await asyncio.wait_for(probe(), timeout=_CHECK_TIMEOUT_SECONDS)
            checks[name] = "ok"
        except Exception:
            checks[name] = "fail"

    healthy = all(v == "ok" for v in checks.values())
    return JSONResponse(
        {"status": "ready" if healthy else "degraded", "checks": checks},
        status_code=200 if healthy else 503,
    )
