"""Staff user management (owner only)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from app.core.config import Settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.permissions import Role
from app.core.security import hash_password
from app.models.user import User
from app.repositories.users import SessionRepository, UserRepository
from app.services.audit import AuditService
from app.services.context import ActorContext
from app.services.passwords import validate_password


def _snapshot(user: User) -> dict[str, Any]:
    return {
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
    }


class UserService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.db = session
        self.settings = settings
        self.users = UserRepository(session)
        self.sessions = SessionRepository(session)
        self.audit = AuditService(session)

    async def list_users(self) -> list[User]:
        return await self.users.list_all()

    async def create(
        self, username: str, full_name: str, role: Role, password: str, ctx: ActorContext
    ) -> User:
        username = username.strip().lower()
        validate_password(password, username, self.settings)
        if await self.users.get_by_username(username):
            raise ConflictError("That username is already taken.", code="username_taken")
        user = User(
            username=username,
            full_name=full_name.strip(),
            role=role.value,
            password_hash=hash_password(password, self.settings),
        )
        self.users.add(user)
        try:
            await self.db.flush()
        except IntegrityError as exc:  # concurrent create of the same username
            await self.db.rollback()
            raise ConflictError("That username is already taken.", code="username_taken") from exc
        self.audit.record(ctx, "user.created", "user", str(user.id), after=_snapshot(user))
        await self.db.commit()
        return user

    async def update(
        self,
        user_id: uuid.UUID,
        version: int,
        ctx: ActorContext,
        full_name: str | None = None,
        role: Role | None = None,
        is_active: bool | None = None,
    ) -> User:
        user = await self.users.get(user_id)
        if user is None:
            raise NotFoundError("We could not find that user.")
        if user.version != version:
            raise ConflictError(
                "This user was changed by someone else. Please reload and try again.",
                code="stale_version",
            )
        before = _snapshot(user)
        new_role = role.value if role is not None else user.role
        new_active = user.is_active if is_active is None else is_active

        if user.id == ctx.user_id and (new_role != user.role or not new_active):
            raise AppError(
                "You cannot change your own role or deactivate yourself.",
                code="self_change_blocked",
                status_code=409,
            )
        losing_owner = (
            user.role == "owner" and user.is_active and (new_role != "owner" or not new_active)
        )
        if losing_owner and await self.users.count_active_owners() <= 1:
            raise AppError(
                "There must always be at least one active owner.",
                code="last_owner",
                status_code=409,
            )

        if full_name is not None:
            user.full_name = full_name.strip()
        user.role = new_role
        user.is_active = new_active
        if not new_active:
            await self.sessions.delete_for_user(user.id)
        self.audit.record(
            ctx, "user.updated", "user", str(user.id), before=before, after=_snapshot(user)
        )
        try:
            await self.db.commit()
        except StaleDataError as exc:
            await self.db.rollback()
            raise ConflictError(
                "This user was changed by someone else. Please reload and try again.",
                code="stale_version",
            ) from exc
        return user

    async def reset_password(
        self, user_id: uuid.UUID, new_password: str, ctx: ActorContext
    ) -> None:
        user = await self.users.get(user_id)
        if user is None:
            raise NotFoundError("We could not find that user.")
        validate_password(new_password, user.username, self.settings)
        user.password_hash = hash_password(new_password, self.settings)
        user.failed_login_count = 0
        user.locked_until = None
        await self.sessions.delete_for_user(user.id)
        self.audit.record(ctx, "user.password_reset", "user", str(user.id))
        await self.db.commit()
