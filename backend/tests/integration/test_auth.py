"""Login, sessions, CSRF, lockout, expiry - against real PostgreSQL."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text

from app.core.permissions import Role
from app.core.security import hash_token
from app.models.user import User
from tests.conftest import ORIGIN, PASSWORD, FakeClock, csrf, login

pytestmark = pytest.mark.integration

CreateUser = Callable[..., Awaitable[User]]
LOGIN = "/api/v1/auth/login"


async def test_login_sets_secure_cookie_and_returns_csrf(
    client: httpx.AsyncClient, create_user: CreateUser
) -> None:
    await create_user("cashier1", Role.CASHIER)
    response = await client.post(LOGIN, json={"username": "cashier1", "password": PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["username"] == "cashier1"
    assert body["user"]["role"] == "cashier"
    assert "password_hash" not in response.text
    assert len(body["csrf_token"]) == 64
    assert "sessions.operate" in body["permissions"]
    assert "users.manage" not in body["permissions"]
    cookie = response.headers["set-cookie"]
    assert "pba_session=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Path=/" in cookie


async def test_username_is_case_insensitive(
    client: httpx.AsyncClient, create_user: CreateUser
) -> None:
    await create_user("cashier1")
    response = await client.post(LOGIN, json={"username": " CASHIER1 ", "password": PASSWORD})
    assert response.status_code == 200


async def test_session_token_is_stored_only_as_a_hash(
    client: httpx.AsyncClient, create_user: CreateUser, app: FastAPI
) -> None:
    await create_user("cashier1")
    await login(client, "cashier1")
    token = client.cookies["pba_session"]
    async with app.state.engine.connect() as conn:
        rows = (await conn.execute(text("SELECT token_hash FROM auth_sessions"))).scalars().all()
    assert rows == [hash_token(token)]
    assert token not in rows


async def test_wrong_password_and_unknown_user_give_identical_answers(
    client: httpx.AsyncClient, create_user: CreateUser
) -> None:
    await create_user("cashier1")
    wrong = await client.post(LOGIN, json={"username": "cashier1", "password": "nope-nope-nope"})
    unknown = await client.post(LOGIN, json={"username": "ghost", "password": "nope-nope-nope"})
    assert wrong.status_code == unknown.status_code == 401
    w, u = wrong.json()["error"], unknown.json()["error"]
    assert (w["code"], w["message"]) == (u["code"], u["message"])


async def test_deactivated_user_cannot_log_in(
    client: httpx.AsyncClient, create_user: CreateUser
) -> None:
    await create_user("gone", active=False)
    response = await client.post(LOGIN, json={"username": "gone", "password": PASSWORD})
    assert response.status_code == 401


async def test_login_rejects_unknown_fields_and_missing_values(client: httpx.AsyncClient) -> None:
    extra = await client.post(LOGIN, json={"username": "a", "password": "b", "role": "owner"})
    assert extra.status_code == 422
    missing = await client.post(LOGIN, json={"username": "a"})
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "validation_error"


async def test_lockout_blocks_even_the_correct_password_then_expires(
    client: httpx.AsyncClient, create_user: CreateUser, clock: FakeClock
) -> None:
    await create_user("cashier1")
    for _ in range(3):  # threshold in test settings
        bad = await client.post(LOGIN, json={"username": "cashier1", "password": "wrong-wrong-1"})
        assert bad.status_code == 401

    locked = await client.post(LOGIN, json={"username": "cashier1", "password": PASSWORD})
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "login_locked"
    assert locked.headers["retry-after"] == "30"

    clock.advance(seconds=31)
    ok = await client.post(LOGIN, json={"username": "cashier1", "password": PASSWORD})
    assert ok.status_code == 200


async def test_repeated_failures_after_unlock_lock_for_longer(
    client: httpx.AsyncClient, create_user: CreateUser, clock: FakeClock
) -> None:
    await create_user("cashier1")
    for _ in range(3):
        await client.post(LOGIN, json={"username": "cashier1", "password": "wrong-wrong-1"})
    clock.advance(seconds=31)
    await client.post(LOGIN, json={"username": "cashier1", "password": "wrong-wrong-1"})
    locked = await client.post(LOGIN, json={"username": "cashier1", "password": PASSWORD})
    assert locked.status_code == 429
    assert locked.headers["retry-after"] == "60"  # doubled


async def test_successful_login_resets_failure_counter(
    client: httpx.AsyncClient, create_user: CreateUser
) -> None:
    await create_user("cashier1")
    for _ in range(2):
        await client.post(LOGIN, json={"username": "cashier1", "password": "wrong-wrong-1"})
    await login(client, "cashier1")
    for _ in range(2):  # two more failures must NOT lock (counter was reset)
        await client.post(LOGIN, json={"username": "cashier1", "password": "wrong-wrong-1"})
    again = await client.post(LOGIN, json={"username": "cashier1", "password": PASSWORD})
    assert again.status_code == 200


async def test_me_requires_a_session(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


async def test_me_returns_user_and_fresh_csrf(
    client: httpx.AsyncClient, create_user: CreateUser
) -> None:
    await create_user("cashier1")
    data = await login(client, "cashier1")
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["username"] == "cashier1"
    assert me.json()["csrf_token"] == data["csrf_token"]


async def test_forged_cookie_is_rejected(client: httpx.AsyncClient) -> None:
    client.cookies.set("pba_session", "A" * 43)
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_state_changing_request_needs_the_csrf_token(
    client: httpx.AsyncClient, create_user: CreateUser
) -> None:
    await create_user("cashier1")
    data = await login(client, "cashier1")
    missing = await client.post("/api/v1/auth/logout")
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "csrf_failed"
    wrong = await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "0" * 64})
    assert wrong.status_code == 403
    assert (await client.get("/api/v1/auth/me")).status_code == 200  # still signed in
    ok = await client.post("/api/v1/auth/logout", headers=csrf(data))
    assert ok.status_code == 204


async def test_csrf_token_of_another_session_is_rejected(
    new_client: Callable[[], httpx.AsyncClient], create_user: CreateUser
) -> None:
    await create_user("cashier1")
    await create_user("cashier2")
    async with new_client() as a, new_client() as b:
        await login(a, "cashier1")
        data_b = await login(b, "cashier2")
        response = await a.post("/api/v1/auth/logout", headers=csrf(data_b))
        assert response.status_code == 403


async def test_cross_site_origin_is_blocked(
    client: httpx.AsyncClient, create_user: CreateUser
) -> None:
    await create_user("cashier1")
    data = await login(client, "cashier1")
    evil = await client.post(
        "/api/v1/auth/logout",
        headers={"X-CSRF-Token": data["csrf_token"], "Origin": "https://evil.example"},
    )
    assert evil.status_code == 403
    assert evil.json()["error"]["code"] == "origin_not_allowed"
    blocked_login = await client.post(
        LOGIN,
        json={"username": "cashier1", "password": PASSWORD},
        headers={"Origin": "https://evil.example"},
    )
    assert blocked_login.status_code == 403


async def test_logout_ends_the_session_server_side(
    client: httpx.AsyncClient, create_user: CreateUser, app: FastAPI
) -> None:
    await create_user("cashier1")
    data = await login(client, "cashier1")
    token = client.cookies["pba_session"]
    assert (await client.post("/api/v1/auth/logout", headers=csrf(data))).status_code == 204
    # Replaying the old cookie must fail: the session is gone, not just the browser cookie.
    client.cookies.set("pba_session", token)
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_idle_session_expires(
    client: httpx.AsyncClient, create_user: CreateUser, clock: FakeClock
) -> None:
    await create_user("cashier1")
    await login(client, "cashier1")
    clock.advance(minutes=61)  # idle limit in test settings is 60
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_expired"


async def test_activity_keeps_a_session_alive_until_the_absolute_limit(
    client: httpx.AsyncClient, create_user: CreateUser, clock: FakeClock
) -> None:
    await create_user("cashier1")
    await login(client, "cashier1")
    for _ in range(9):  # 9 x 55 min = 495 min, each step within the idle window
        clock.advance(minutes=55)
        assert (await client.get("/api/v1/auth/me")).status_code == 200
    for _ in range(2):  # now past the 600 min absolute limit
        clock.advance(minutes=55)
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_expired"


async def test_logout_everywhere_ends_all_devices(
    new_client: Callable[[], httpx.AsyncClient], create_user: CreateUser
) -> None:
    await create_user("cashier1")
    async with new_client() as phone, new_client() as tablet:
        await login(phone, "cashier1")
        tablet_data = await login(tablet, "cashier1")
        response = await tablet.post("/api/v1/auth/logout-all", headers=csrf(tablet_data))
        assert response.status_code == 204
        assert (await phone.get("/api/v1/auth/me")).status_code == 401
        assert (await tablet.get("/api/v1/auth/me")).status_code == 401


async def test_change_password_rules_and_effects(
    new_client: Callable[[], httpx.AsyncClient], create_user: CreateUser
) -> None:
    await create_user("cashier1")
    new_password = "Another-Strong-Pass-7"
    async with new_client() as phone, new_client() as tablet:
        await login(phone, "cashier1")
        data = await login(tablet, "cashier1")
        path, headers = "/api/v1/auth/change-password", csrf(data)

        wrong = await tablet.post(
            path, headers=headers, json={"current_password": "nope", "new_password": new_password}
        )
        assert wrong.status_code == 401
        weak = await tablet.post(
            path, headers=headers, json={"current_password": PASSWORD, "new_password": "short"}
        )
        assert weak.status_code == 422
        assert weak.json()["error"]["code"] == "weak_password"

        ok = await tablet.post(
            path,
            headers=headers,
            json={"current_password": PASSWORD, "new_password": new_password},
        )
        assert ok.status_code == 204
        assert (await tablet.get("/api/v1/auth/me")).status_code == 200  # this device stays in
        assert (await phone.get("/api/v1/auth/me")).status_code == 401  # others are signed out

    async with new_client() as fresh:
        old = await fresh.post(LOGIN, json={"username": "cashier1", "password": PASSWORD})
        assert old.status_code == 401
        new = await fresh.post(LOGIN, json={"username": "cashier1", "password": new_password})
        assert new.status_code == 200
    assert ORIGIN  # origin constant is used by csrf() helper
