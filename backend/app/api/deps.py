"""FastAPI dependencies: settings, database, Redis, authentication, CSRF, permissions."""

from __future__ import annotations

import ipaddress
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import PermissionDenied
from app.core.permissions import Permission, Role, has_permission
from app.core.request_context import get_request_id
from app.core.security import csrf_matches
from app.services.auth import AuthContext, AuthService
from app.services.context import ActorContext

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_clock(request: Request) -> Callable[[], datetime]:
    clock: Callable[[], datetime] = request.app.state.clock
    return clock


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    """One session per request. Services commit explicitly; anything uncommitted is rolled back."""
    async with request.app.state.sessionmaker() as session:
        yield session


def get_redis(request: Request) -> Redis:
    redis: Redis = request.app.state.redis
    return redis


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
DbDep = Annotated[AsyncSession, Depends(get_db)]
ClockDep = Annotated[Callable[[], datetime], Depends(get_clock)]


def client_ip(request: Request, settings: Settings) -> str | None:
    """The caller's IP. Proxy headers are honoured only when explicitly trusted."""
    if settings.trust_proxy_headers:
        candidate = request.headers.get("x-real-ip", "").strip()
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            pass
    return request.client.host if request.client else None


async def origin_guard(request: Request, settings: SettingsDep) -> None:
    """Reject cross-site browser requests whose Origin is not on the allowlist."""
    if request.method in SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin is not None and origin not in settings.allowed_origins:
        raise PermissionDenied(
            "This request came from an unexpected website.", code="origin_not_allowed"
        )


def anonymous_actor(request: Request, settings: Settings) -> ActorContext:
    """Actor context for requests with no signed-in user (login)."""
    return ActorContext(None, None, get_request_id(), client_ip(request, settings))


async def get_auth_context(
    request: Request, db: DbDep, settings: SettingsDep, clock: ClockDep
) -> AuthContext:
    """Authenticate the session cookie and enforce CSRF on state-changing methods.

    Every protected endpoint depends on this, so CSRF cannot be forgotten on a new route.
    """
    from app.core.errors import AuthenticationError

    token = request.cookies.get(settings.cookie_name)
    if not token:
        raise AuthenticationError("Please sign in to continue.", code="unauthenticated")
    if request.method not in SAFE_METHODS and not csrf_matches(
        token, request.headers.get("x-csrf-token"), settings
    ):
        raise PermissionDenied(
            "Your session check failed. Please refresh the page and try again.",
            code="csrf_failed",
        )
    return await AuthService(db, settings, clock).authenticate(token)


AuthDep = Annotated[AuthContext, Depends(get_auth_context)]


def require(*permissions: Permission) -> Callable[..., Awaitable[AuthContext]]:
    """Dependency factory: the caller must be signed in and hold every listed permission."""

    async def dependency(auth: AuthDep) -> AuthContext:
        role = Role(auth.user.role)
        if not all(has_permission(role, p) for p in permissions):
            raise PermissionDenied("You do not have permission to do that.")
        return auth

    dependency.required_permissions = permissions  # type: ignore[attr-defined]
    return dependency


def actor_for(auth: AuthContext, request: Request, settings: Settings) -> ActorContext:
    """Actor context for an authenticated request."""
    return ActorContext(
        auth.user.id, auth.user.role, get_request_id(), client_ip(request, settings)
    )
