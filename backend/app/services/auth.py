"""Authentication: login with lockout, server-side sessions, logout, password change."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AuthenticationError, RateLimitedError
from app.core.security import (
    dummy_hash,
    hash_password,
    hash_token,
    needs_rehash,
    new_session_token,
    verify_password,
)
from app.models.user import AuthSession, User
from app.repositories.users import SessionRepository, UserRepository
from app.services.audit import AuditService
from app.services.context import ActorContext
from app.services.passwords import validate_password

INVALID_CREDENTIALS = "Wrong username or password."


@dataclass(frozen=True)
class AuthContext:
    """An authenticated request: the user, their session and the raw session token."""

    user: User
    session: AuthSession
    token: str


def lockout_seconds(failures: int, settings: Settings) -> int:
    """Exponential backoff: 0 below the threshold, then base * 2^(n) capped at the maximum."""
    if failures < settings.lockout_threshold:
        return 0
    exponent = failures - settings.lockout_threshold
    return min(settings.lockout_base_seconds * (2**exponent), settings.lockout_max_seconds)


class AuthService:
    def __init__(
        self, session: AsyncSession, settings: Settings, clock: Callable[[], datetime]
    ) -> None:
        self.db = session
        self.settings = settings
        self.clock = clock
        self.users = UserRepository(session)
        self.sessions = SessionRepository(session)
        self.audit = AuditService(session)

    async def login(
        self, username: str, password: str, ctx: ActorContext, user_agent: str | None
    ) -> tuple[User, str]:
        """Verify credentials and open a session. Returns the user and the raw session token."""
        now = self.clock()
        user = await self.users.get_by_username(username.strip().lower())

        if user is None or not user.is_active:
            # Equalise timing so response time does not reveal which usernames exist.
            verify_password(dummy_hash(self.settings), password, self.settings)
            raise AuthenticationError(INVALID_CREDENTIALS, code="invalid_credentials")

        if user.locked_until and user.locked_until > now:
            wait = math.ceil((user.locked_until - now).total_seconds())
            raise RateLimitedError(
                f"Too many wrong attempts. Please wait {wait} seconds and try again.",
                code="login_locked",
                headers={"Retry-After": str(wait)},
            )

        if not verify_password(user.password_hash, password, self.settings):
            await self._register_failure(user, now, ctx)
            raise AuthenticationError(INVALID_CREDENTIALS, code="invalid_credentials")

        user.failed_login_count = 0
        user.locked_until = None
        if needs_rehash(user.password_hash, self.settings):
            user.password_hash = hash_password(password, self.settings)

        token = new_session_token()
        self.sessions.add(
            AuthSession(
                user_id=user.id,
                token_hash=hash_token(token),
                created_at=now,
                last_seen_at=now,
                expires_at=now + timedelta(minutes=self.settings.session_absolute_minutes),
                ip=ctx.ip,
                user_agent=(user_agent or "")[:255] or None,
            )
        )
        self.audit.record(
            ActorContext(user.id, user.role, ctx.request_id, ctx.ip),
            "auth.login",
            "user",
            str(user.id),
        )
        await self.db.commit()
        return user, token

    async def _register_failure(self, user: User, now: datetime, ctx: ActorContext) -> None:
        user.failed_login_count += 1
        wait = lockout_seconds(user.failed_login_count, self.settings)
        if wait:
            user.locked_until = now + timedelta(seconds=wait)
        self.audit.record(
            ActorContext(user.id, user.role, ctx.request_id, ctx.ip),
            "auth.login_failed",
            "user",
            str(user.id),
            after={"failed_login_count": user.failed_login_count, "locked_seconds": wait},
        )
        await self.db.commit()

    async def authenticate(self, token: str) -> AuthContext:
        """Resolve a session token to a user, enforcing idle and absolute expiry."""
        now = self.clock()
        auth_session = await self.sessions.get_by_token_hash(hash_token(token))
        if auth_session is None:
            raise AuthenticationError("Please sign in to continue.", code="unauthenticated")

        idle = timedelta(minutes=self.settings.session_idle_minutes)
        expired = auth_session.expires_at <= now or now - auth_session.last_seen_at > idle
        if expired or not auth_session.user.is_active:
            await self.sessions.delete_by_token_hash(auth_session.token_hash)
            await self.db.commit()
            raise AuthenticationError(
                "Your session has ended. Please sign in again.", code="session_expired"
            )

        if (now - auth_session.last_seen_at).total_seconds() >= self.settings.session_touch_seconds:
            auth_session.last_seen_at = now
            await self.db.commit()
        return AuthContext(user=auth_session.user, session=auth_session, token=token)

    async def logout(self, auth: AuthContext, ctx: ActorContext) -> None:
        """End the current session."""
        await self.sessions.delete_by_token_hash(auth.session.token_hash)
        self.audit.record(ctx, "auth.logout", "user", str(auth.user.id))
        await self.db.commit()

    async def logout_everywhere(self, auth: AuthContext, ctx: ActorContext) -> int:
        """End every session of the current user."""
        count = await self.sessions.delete_for_user(auth.user.id)
        self.audit.record(
            ctx, "auth.logout_all", "user", str(auth.user.id), after={"sessions_ended": count}
        )
        await self.db.commit()
        return count

    async def change_password(
        self, auth: AuthContext, current: str, new: str, ctx: ActorContext
    ) -> None:
        """Change own password; all other sessions are ended."""
        user = auth.user
        if not verify_password(user.password_hash, current, self.settings):
            raise AuthenticationError(
                "Your current password is not correct.", code="invalid_credentials"
            )
        validate_password(new, user.username, self.settings)
        user.password_hash = hash_password(new, self.settings)
        await self.sessions.delete_for_user(user.id)
        self.sessions.add(
            AuthSession(
                user_id=user.id,
                token_hash=auth.session.token_hash,
                created_at=auth.session.created_at,
                last_seen_at=self.clock(),
                expires_at=auth.session.expires_at,
                ip=auth.session.ip,
                user_agent=auth.session.user_agent,
            )
        )
        self.audit.record(ctx, "auth.password_changed", "user", str(user.id))
        await self.db.commit()
