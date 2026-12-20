"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from fastapi import Depends, FastAPI

from app.api import health
from app.api.deps import origin_guard
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.db import create_engine, create_sessionmaker
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.models.base import utcnow


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Stateless: all state lives in PostgreSQL and Redis."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings)
        redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)
        app.state.engine = engine
        app.state.sessionmaker = create_sessionmaker(engine)
        app.state.redis = redis_client
        try:
            yield
        finally:  # graceful shutdown: release exactly the connections this lifespan opened
            await redis_client.aclose()
            await engine.dispose()

    app = FastAPI(
        title="PBA Club Manager API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/v1/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/api/v1/openapi.json" if settings.docs_enabled else None,
        dependencies=[Depends(origin_guard)],
    )
    app.state.settings = settings
    app.state.clock = utcnow

    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(api_router)
    return app


def get_app() -> FastAPI:
    """Entry point for ``uvicorn app.main:get_app --factory``."""
    return create_app()
