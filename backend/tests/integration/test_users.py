"""User management: permission matrix, validation, concurrency and safety rules."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx
import pytest
from fastapi import FastAPI

from app.core.errors import AppError
from app.core.permissions import Role
from app.models.user import User
from app.services.context import ActorContext
from app.services.users import UserService
from tests.conftest import PASSWORD, csrf, login

pytestmark = pytest.mark.integration

CreateUser = Callable[..., Awaitable[User]]
NewClient = Callable[[], httpx.AsyncClient]
NEW_USER = {
    "username": "newcashier",
    "full_name": "New Cashier",
    "role": "cashier",
    "password": "Fresh-Password-42",
}


@asynccontextmanager
async def signed_in(
    new_client: NewClient, create_user: CreateUser, role: Role
) -> AsyncIterator[tuple[httpx.AsyncClient, dict[str, str], User]]:
    """A client signed in as a freshly created user of ``role``; closed on exit."""
    user = await create_user(f"{role.value}1", role)
    async with new_client() as c:
        data = await login(c, user.username)
        yield c, csrf(data), user


async def user_by_name(c: httpx.AsyncClient, username: str) -> dict[str, object]:
    users = (await c.get("/api/v1/users")).json()
    return next(u for u in users if u["username"] == username)  # type: ignore[no-any-return]


def admin_endpoints(target: uuid.UUID) -> list[tuple[str, str, dict[str, object] | None]]:
    return [
        ("GET", "/api/v1/users", None),
        ("POST", "/api/v1/users", NEW_USER),
        ("PATCH", f"/api/v1/users/{target}", {"version": 1, "full_name": "X"}),
        ("POST", f"/api/v1/users/{target}/reset-password", {"new_password": "Fresh-Password-42"}),
        ("GET", "/api/v1/audit", None),
    ]


@pytest.mark.security
@pytest.mark.parametrize("role", [Role.MANAGER, Role.CASHIER])
async def test_non_owners_are_denied_every_admin_endpoint(
    role: Role, new_client: NewClient, create_user: CreateUser
) -> None:
    target = await create_user("target", Role.CASHIER)
    async with signed_in(new_client, create_user, role) as (c, headers, _):
        for method, path, body in admin_endpoints(target.id):
            response = await c.request(method, path, json=body, headers=headers)
            assert response.status_code == 403, f"{role} {method} {path}"
            assert response.json()["error"]["code"] == "forbidden"


@pytest.mark.security
async def test_anonymous_is_denied_every_admin_endpoint(
    client: httpx.AsyncClient, create_user: CreateUser
) -> None:
    target = await create_user("target", Role.CASHIER)
    for method, path, body in admin_endpoints(target.id):
        response = await client.request(method, path, json=body)
        assert response.status_code == 401, f"{method} {path}"


async def test_owner_can_create_list_and_new_user_can_log_in(
    new_client: NewClient, create_user: CreateUser
) -> None:
    async with (
        signed_in(new_client, create_user, Role.OWNER) as (c, headers, _),
        new_client() as other,
    ):
        created = await c.post("/api/v1/users", json=NEW_USER, headers=headers)
        assert created.status_code == 201
        assert created.json()["username"] == "newcashier"
        assert "password" not in created.text
        listing = await c.get("/api/v1/users")
        assert {u["username"] for u in listing.json()} == {"owner1", "newcashier"}
        data = await login(other, "newcashier", NEW_USER["password"])
        assert data["user"]["role"] == "cashier"


async def test_create_validation_and_duplicates(
    new_client: NewClient, create_user: CreateUser
) -> None:
    async with signed_in(new_client, create_user, Role.OWNER) as (c, headers, _):
        dup = await c.post(
            "/api/v1/users", json={**NEW_USER, "username": "owner1"}, headers=headers
        )
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "username_taken"

        for bad in (
            {**NEW_USER, "username": "Bad Name!"},
            {**NEW_USER, "role": "superadmin"},
            {**NEW_USER, "full_name": ""},
            {**NEW_USER, "is_admin": True},
        ):
            response = await c.post("/api/v1/users", json=bad, headers=headers)
            assert response.status_code == 422, bad

        weak = await c.post("/api/v1/users", json={**NEW_USER, "password": "abc"}, headers=headers)
        assert weak.status_code == 422
        assert weak.json()["error"]["code"] == "weak_password"


async def test_validation_errors_never_echo_submitted_secrets(
    new_client: NewClient, create_user: CreateUser
) -> None:
    secret = "Sup3r-Secret-Value-Do-Not-Echo"
    async with signed_in(new_client, create_user, Role.OWNER) as (c, headers, _):
        response = await c.post(
            "/api/v1/users",
            json={**NEW_USER, "username": "BAD NAME", "password": secret},
            headers=headers,
        )
    assert response.status_code == 422
    assert secret not in response.text


async def test_update_changes_fields_and_bumps_version(
    new_client: NewClient, create_user: CreateUser
) -> None:
    target = await create_user("target", Role.CASHIER)
    async with signed_in(new_client, create_user, Role.OWNER) as (c, headers, _):
        response = await c.patch(
            f"/api/v1/users/{target.id}",
            json={"version": 1, "full_name": "Renamed", "role": "manager"},
            headers=headers,
        )
        assert response.status_code == 200
        assert response.json()["full_name"] == "Renamed"
        assert response.json()["role"] == "manager"
        assert response.json()["version"] == 2


async def test_stale_version_is_a_conflict_not_a_silent_overwrite(
    new_client: NewClient, create_user: CreateUser
) -> None:
    target = await create_user("target", Role.CASHIER)
    async with signed_in(new_client, create_user, Role.OWNER) as (c, headers, _):
        path = f"/api/v1/users/{target.id}"
        first = await c.patch(path, json={"version": 1, "full_name": "First"}, headers=headers)
        assert first.status_code == 200
        stale = await c.patch(path, json={"version": 1, "full_name": "Second"}, headers=headers)
        assert stale.status_code == 409
        assert stale.json()["error"]["code"] == "stale_version"
        assert (await user_by_name(c, "target"))["full_name"] == "First"


async def test_owner_cannot_demote_or_deactivate_themselves(
    new_client: NewClient, create_user: CreateUser
) -> None:
    async with signed_in(new_client, create_user, Role.OWNER) as (c, headers, owner):
        for change in ({"role": "manager"}, {"is_active": False}):
            response = await c.patch(
                f"/api/v1/users/{owner.id}", json={"version": 1, **change}, headers=headers
            )
            assert response.status_code == 409
            assert response.json()["error"]["code"] == "self_change_blocked"


async def test_the_last_active_owner_can_never_be_removed(
    app: FastAPI, create_user: CreateUser
) -> None:
    """Defence in depth: even a caller that is not the target cannot remove the last owner."""
    only_owner = await create_user("owner1", Role.OWNER)
    ctx = ActorContext(uuid.uuid4(), "owner", "test-request", None)
    async with app.state.sessionmaker() as session:
        service = UserService(session, app.state.settings)
        with pytest.raises(AppError) as deactivate:
            await service.update(only_owner.id, 1, ctx, is_active=False)
        assert deactivate.value.code == "last_owner"
        with pytest.raises(AppError) as demote:
            await service.update(only_owner.id, 1, ctx, role=Role.MANAGER)
        assert demote.value.code == "last_owner"


async def test_deactivating_a_user_signs_them_out_immediately(
    new_client: NewClient, create_user: CreateUser
) -> None:
    await create_user("victim", Role.CASHIER)
    async with (
        signed_in(new_client, create_user, Role.OWNER) as (owner, headers, _),
        new_client() as victim,
    ):
        await login(victim, "victim")
        target = await user_by_name(owner, "victim")
        response = await owner.patch(
            f"/api/v1/users/{target['id']}",
            json={"version": target["version"], "is_active": False},
            headers=headers,
        )
        assert response.status_code == 200
        assert (await victim.get("/api/v1/auth/me")).status_code == 401
        retry = await victim.post(
            "/api/v1/auth/login", json={"username": "victim", "password": PASSWORD}
        )
        assert retry.status_code == 401


async def test_reset_password_unlocks_account_and_ends_sessions(
    new_client: NewClient, create_user: CreateUser
) -> None:
    await create_user("staff", Role.CASHIER)
    async with (
        signed_in(new_client, create_user, Role.OWNER) as (owner, headers, _),
        new_client() as staff,
    ):
        await login(staff, "staff")
        for _ in range(3):  # lock the account
            await staff.post(
                "/api/v1/auth/login", json={"username": "staff", "password": "wrong-wrong-1"}
            )
        target = await user_by_name(owner, "staff")
        reset = await owner.post(
            f"/api/v1/users/{target['id']}/reset-password",
            json={"new_password": "Brand-New-Password-5"},
            headers=headers,
        )
        assert reset.status_code == 204
        assert (await staff.get("/api/v1/auth/me")).status_code == 401
        ok = await staff.post(
            "/api/v1/auth/login", json={"username": "staff", "password": "Brand-New-Password-5"}
        )
        assert ok.status_code == 200


async def test_unknown_user_ids_give_not_found(
    new_client: NewClient, create_user: CreateUser
) -> None:
    async with signed_in(new_client, create_user, Role.OWNER) as (c, headers, _):
        ghost = uuid.uuid4()
        patch = await c.patch(f"/api/v1/users/{ghost}", json={"version": 1}, headers=headers)
        assert patch.status_code == 404
        bad_id = await c.patch("/api/v1/users/not-a-uuid", json={"version": 1}, headers=headers)
        assert bad_id.status_code == 422
