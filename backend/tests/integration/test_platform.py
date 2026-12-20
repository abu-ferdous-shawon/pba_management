"""Health, request ids, error format, headers, docs exposure, audit trail, route audit."""

from __future__ import annotations

import json
import logging
import re
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.config import Settings
from app.core.permissions import Role
from app.main import create_app
from app.models.user import User
from tests.conftest import csrf, login

pytestmark = pytest.mark.integration

CreateUser = Callable[..., Awaitable[User]]


# ---------------------------------------------------------------- health


async def test_live_does_not_need_dependencies(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_health_probes_accept_head_requests(client: httpx.AsyncClient) -> None:
    """Many load balancers probe with HEAD."""
    assert (await client.head("/health/live")).status_code == 200
    assert (await client.head("/health/ready")).status_code == 200


async def test_ready_reports_database_and_redis(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok", "redis": "ok"}}


class _BrokenRedis:
    async def ping(self) -> None:
        raise ConnectionError("redis is down")


class _BrokenSessionmaker:
    def __call__(self) -> Any:
        raise ConnectionError("database is down")


async def test_ready_fails_when_redis_is_down(app: FastAPI, client: httpx.AsyncClient) -> None:
    app.state.redis = _BrokenRedis()
    response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "redis": "fail"}


async def test_ready_fails_when_database_is_down(app: FastAPI, client: httpx.AsyncClient) -> None:
    app.state.sessionmaker = _BrokenSessionmaker()
    response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "fail", "redis": "ok"}
    assert response.json()["status"] == "degraded"


# ---------------------------------------------------------------- request id, headers, errors


async def test_request_id_is_generated_and_echoed(client: httpx.AsyncClient) -> None:
    generated = await client.get("/health/live")
    assert len(generated.headers["x-request-id"]) == 32
    echoed = await client.get("/health/live", headers={"X-Request-ID": "trace-abc-12345"})
    assert echoed.headers["x-request-id"] == "trace-abc-12345"


async def test_hostile_request_id_is_replaced(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/live", headers={"X-Request-ID": "evil\r\nSet-Cookie: x=1"})
    assert "evil" not in response.headers["x-request-id"]
    assert "set-cookie" not in response.headers


async def test_security_headers_and_no_store_on_api(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/auth/me")
    h = response.headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "no-referrer"
    assert "geolocation=()" in h["permissions-policy"]
    assert "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["cache-control"] == "no-store"


async def test_error_format_is_consistent_and_carries_request_id(client: httpx.AsyncClient) -> None:
    for path, status in (("/nope", 404), ("/api/v1/auth/me", 401)):
        response = await client.get(path)
        assert response.status_code == status
        error = response.json()["error"]
        assert set(error) == {"code", "message", "details", "request_id"}
        assert error["request_id"] == response.headers["x-request-id"]


async def test_unhandled_exception_returns_friendly_500_without_stack_trace(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    async def boom() -> None:
        raise RuntimeError("secret internal detail: db password=hunter2")

    app.add_api_route("/__boom", boom, methods=["GET"])
    response = await client.get("/__boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "hunter2" not in response.text
    assert "Traceback" not in response.text


async def test_method_not_allowed_is_friendly(client: httpx.AsyncClient) -> None:
    response = await client.delete("/health/live")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "http_405"


async def test_access_log_has_request_id_and_never_the_query_string(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.access"):
        await client.get("/health/live?q=01712345678", headers={"X-Request-ID": "trace-log-12345"})
    records = [r for r in caplog.records if r.name == "app.access"]
    assert records
    line = records[-1]
    assert line.path == "/health/live"  # type: ignore[attr-defined]
    assert line.status == 200  # type: ignore[attr-defined]
    assert "01712345678" not in json.dumps(line.__dict__, default=str)


# ---------------------------------------------------------------- docs exposure


async def test_openapi_docs_are_dev_only(settings: Settings, client: httpx.AsyncClient) -> None:
    assert (await client.get("/api/v1/docs")).status_code == 404
    assert (await client.get("/api/v1/openapi.json")).status_code == 404
    dev_app = create_app(settings.model_copy(update={"env": "dev"}))
    transport = httpx.ASGITransport(app=dev_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as dev:
        assert (await dev.get("/api/v1/openapi.json")).status_code == 200


# ---------------------------------------------------------------- audit trail


async def test_audit_log_is_append_only_at_the_database_level(app: FastAPI) -> None:
    async with app.state.engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO audit_log (action, entity_type) VALUES ('test.append', 'test')")
        )
    for statement in (
        "UPDATE audit_log SET action = 'tampered' WHERE action = 'test.append'",
        "DELETE FROM audit_log WHERE action = 'test.append'",
        "TRUNCATE audit_log",
    ):
        with pytest.raises(DBAPIError, match="append-only"):
            async with app.state.engine.begin() as conn:
                await conn.execute(text(statement))


async def test_audit_entries_record_who_what_and_never_secrets(
    new_client: Callable[[], httpx.AsyncClient], create_user: CreateUser
) -> None:
    await create_user("owner1", Role.OWNER)
    async with new_client() as c:
        data = await login(c, "owner1")
        password = "Fresh-Password-42"
        created = await c.post(
            "/api/v1/users",
            json={
                "username": "audited",
                "full_name": "Audited",
                "role": "cashier",
                "password": password,
            },
            headers=csrf(data),
        )
        assert created.status_code == 201
        entries = (await c.get("/api/v1/audit?limit=50")).json()

    assert password not in json.dumps(entries)
    assert "password_hash" not in json.dumps(entries)
    mine = [e for e in entries if e["entity_id"] == created.json()["id"]]
    assert [e["action"] for e in mine] == ["user.created"]
    assert mine[0]["actor_role"] == "owner"
    assert mine[0]["after"]["username"] == "audited"
    assert mine[0]["request_id"]
    assert any(e["action"] == "auth.login" for e in entries)


async def test_failed_login_is_audited(
    client: httpx.AsyncClient, create_user: CreateUser, app: FastAPI
) -> None:
    user = await create_user("cashier1")
    await client.post(
        "/api/v1/auth/login", json={"username": "cashier1", "password": "wrong-wrong-1"}
    )
    async with app.state.engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT action, after FROM audit_log WHERE entity_id = :id "
                    "AND action = 'auth.login_failed'"
                ),
                {"id": str(user.id)},
            )
        ).all()
    assert len(rows) == 1
    assert rows[0].after["failed_login_count"] == 1
    assert "Correct-Horse" not in json.dumps(rows[0].after)


# ---------------------------------------------------------------- route audit

PUBLIC_ROUTES = {("post", "/api/v1/auth/login")}
WRITE_METHODS = {"post", "put", "patch", "delete"}


def _api_operations(app: FastAPI) -> list[tuple[str, str, str]]:
    """Every (method, path template, concrete url) under /api/v1, read from the OpenAPI schema."""
    found: list[tuple[str, str, str]] = []
    for path, operations in app.openapi()["paths"].items():
        if not path.startswith("/api/v1"):
            continue
        url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)
        found.extend((method, path, url) for method in operations)
    return found


@pytest.mark.security
async def test_every_api_route_rejects_anonymous_callers(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    """Black-box: fails the build if someone adds an endpoint and forgets authentication."""
    checked = 0
    for method, path, url in _api_operations(app):
        if (method, path) in PUBLIC_ROUTES:
            continue
        body = {} if method in WRITE_METHODS else None
        response = await client.request(method.upper(), url, json=body)
        assert response.status_code == 401, f"{method.upper()} {path} is reachable anonymously"
        checked += 1
    assert checked >= 8  # guards against this test silently checking nothing


@pytest.mark.security
async def test_every_write_route_enforces_csrf(
    app: FastAPI, client: httpx.AsyncClient, create_user: CreateUser
) -> None:
    """A signed-in browser that omits the CSRF token is refused on every state-changing route."""
    await create_user("owner1", Role.OWNER)
    await login(client, "owner1")
    checked = 0
    for method, path, url in _api_operations(app):
        if method not in WRITE_METHODS or (method, path) in PUBLIC_ROUTES:
            continue
        response = await client.request(method.upper(), url, json={})
        assert response.status_code == 403, (
            f"{method.upper()} {path} accepted a request without CSRF"
        )
        assert response.json()["error"]["code"] == "csrf_failed"
        checked += 1
    assert checked >= 5
