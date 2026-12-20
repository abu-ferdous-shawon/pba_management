"""Settings validation, lockout backoff, password policy, logging format."""

from __future__ import annotations

import json
import logging

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.errors import AppError
from app.core.logging import JsonFormatter
from app.core.request_context import is_valid_request_id, set_request_id
from app.services.auth import lockout_seconds
from app.services.passwords import validate_password

GOOD_SECRET = "x" * 40


def prod(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "env": "prod",
        "secret_key": GOOD_SECRET,
        "cookie_secure": True,
        "allowed_origins": ["https://club.example.com"],
    }
    return Settings(**{**base, **overrides})  # type: ignore[arg-type]


def test_valid_production_settings_are_accepted() -> None:
    assert prod().docs_enabled is False


@pytest.mark.parametrize(
    "overrides",
    [
        {"secret_key": "short"},
        {"secret_key": "dev-only-insecure-secret-key-change-me-0123456789"},
        {"cookie_secure": False},
        {"allowed_origins": ["*"]},
        {"allowed_origins": ["http://club.example.com"]},
    ],
)
def test_insecure_production_settings_are_refused(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        prod(**overrides)


def test_docs_are_enabled_in_dev_only() -> None:
    assert Settings(env="dev").docs_enabled
    assert not Settings(env="test").docs_enabled


def test_lockout_backoff_is_exponential_and_capped() -> None:
    s = Settings(lockout_threshold=5, lockout_base_seconds=30, lockout_max_seconds=900)
    assert [lockout_seconds(n, s) for n in range(1, 5)] == [0, 0, 0, 0]
    assert [lockout_seconds(n, s) for n in range(5, 10)] == [30, 60, 120, 240, 480]
    assert lockout_seconds(10, s) == 900
    assert lockout_seconds(500, s) == 900


@pytest.mark.parametrize(
    "password",
    ["short", "1234567890123", "aaaaaaaaaaaa", "myusername-is-in-here"],
)
def test_weak_passwords_are_rejected(password: str) -> None:
    with pytest.raises(AppError) as err:
        validate_password(password, "myusername", Settings())
    assert err.value.code == "weak_password"
    assert err.value.status_code == 422


def test_reasonable_password_is_accepted() -> None:
    validate_password("Correct-Horse-9", "cashier1", Settings())


@pytest.mark.parametrize(
    ("value", "valid"),
    [("abcdef123456", True), ("a" * 64, True), ("short", False), ("bad id!", False), (None, False)],
)
def test_request_id_validation(value: str | None, valid: bool) -> None:
    assert is_valid_request_id(value) is valid


def test_json_log_format_has_request_id_and_extras() -> None:
    set_request_id("req-12345678")
    record = logging.LogRecord("app.access", logging.INFO, "f.py", 1, "request", (), None)
    record.status = 200  # type: ignore[attr-defined]
    payload = json.loads(JsonFormatter().format(record))
    assert payload["request_id"] == "req-12345678"
    assert payload["status"] == 200
    assert payload["level"] == "INFO"
    assert payload["msg"] == "request"
