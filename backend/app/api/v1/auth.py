"""Authentication endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from app.api.deps import (
    AuthDep,
    ClockDep,
    DbDep,
    SettingsDep,
    actor_for,
    anonymous_actor,
)
from app.core.config import Settings
from app.core.permissions import ROLE_PERMISSIONS, Role
from app.core.security import csrf_token_for
from app.schemas.auth import ChangePasswordRequest, LoginRequest, SessionOut, UserOut
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _session_out(auth_user: object, token: str, settings: Settings) -> SessionOut:
    user = UserOut.model_validate(auth_user)
    perms = sorted(p.value for p in ROLE_PERMISSIONS[Role(user.role)])
    return SessionOut(user=user, csrf_token=csrf_token_for(token, settings), permissions=perms)


def _set_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        settings.cookie_name,
        token,
        max_age=settings.session_absolute_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
    clock: ClockDep,
) -> SessionOut:
    """Sign in. Sets an httpOnly session cookie and returns the CSRF token for the SPA."""
    ctx = anonymous_actor(request, settings)
    user, token = await AuthService(db, settings, clock).login(
        body.username, body.password, ctx, request.headers.get("user-agent")
    )
    _set_cookie(response, token, settings)
    return _session_out(user, token, settings)


@router.get("/me")
async def me(auth: AuthDep, settings: SettingsDep) -> SessionOut:
    """The signed-in user, their permissions and a fresh CSRF token."""
    return _session_out(auth.user, auth.token, settings)


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    auth: AuthDep,
    db: DbDep,
    settings: SettingsDep,
    clock: ClockDep,
) -> None:
    await AuthService(db, settings, clock).logout(auth, actor_for(auth, request, settings))
    response.delete_cookie(settings.cookie_name, path="/")


@router.post("/logout-all", status_code=204)
async def logout_all(
    request: Request,
    response: Response,
    auth: AuthDep,
    db: DbDep,
    settings: SettingsDep,
    clock: ClockDep,
) -> None:
    """Sign out of every device."""
    await AuthService(db, settings, clock).logout_everywhere(
        auth, actor_for(auth, request, settings)
    )
    response.delete_cookie(settings.cookie_name, path="/")


@router.post("/change-password", status_code=204)
async def change_password(
    body: ChangePasswordRequest,
    request: Request,
    auth: AuthDep,
    db: DbDep,
    settings: SettingsDep,
    clock: ClockDep,
) -> None:
    """Change your own password. Your other devices are signed out."""
    await AuthService(db, settings, clock).change_password(
        auth, body.current_password, body.new_password, actor_for(auth, request, settings)
    )
