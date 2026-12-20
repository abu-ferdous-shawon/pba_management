"""Staff user management (owner only) and the audit log view."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import DbDep, SettingsDep, actor_for, require
from app.core.permissions import Permission
from app.repositories.audit import AuditRepository
from app.schemas.auth import (
    AuditEntryOut,
    PasswordReset,
    UserCreate,
    UserOut,
    UserUpdate,
)
from app.services.auth import AuthContext
from app.services.users import UserService

router = APIRouter(tags=["users"])

OwnerUsers = Annotated[AuthContext, Depends(require(Permission.USERS_MANAGE))]
OwnerAudit = Annotated[AuthContext, Depends(require(Permission.AUDIT_VIEW))]


@router.get("/users")
async def list_users(_: OwnerUsers, db: DbDep, settings: SettingsDep) -> list[UserOut]:
    users = await UserService(db, settings).list_users()
    return [UserOut.model_validate(u) for u in users]


@router.post("/users", status_code=201)
async def create_user(
    body: UserCreate, request: Request, auth: OwnerUsers, db: DbDep, settings: SettingsDep
) -> UserOut:
    user = await UserService(db, settings).create(
        body.username,
        body.full_name,
        body.role,
        body.password,
        actor_for(auth, request, settings),
    )
    return UserOut.model_validate(user)


@router.patch("/users/{user_id}")
async def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    request: Request,
    auth: OwnerUsers,
    db: DbDep,
    settings: SettingsDep,
) -> UserOut:
    user = await UserService(db, settings).update(
        user_id,
        body.version,
        actor_for(auth, request, settings),
        full_name=body.full_name,
        role=body.role,
        is_active=body.is_active,
    )
    return UserOut.model_validate(user)


@router.post("/users/{user_id}/reset-password", status_code=204)
async def reset_password(
    user_id: uuid.UUID,
    body: PasswordReset,
    request: Request,
    auth: OwnerUsers,
    db: DbDep,
    settings: SettingsDep,
) -> None:
    await UserService(db, settings).reset_password(
        user_id, body.new_password, actor_for(auth, request, settings)
    )


@router.get("/audit")
async def audit_log(
    _: OwnerAudit,
    db: DbDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    action: Annotated[str | None, Query(max_length=64)] = None,
) -> list[AuditEntryOut]:
    entries = await AuditRepository(db).recent(limit=limit, action=action)
    return [AuditEntryOut.model_validate(e) for e in entries]
