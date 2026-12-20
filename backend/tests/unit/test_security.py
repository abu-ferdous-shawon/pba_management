"""Password hashing, session tokens and CSRF tokens."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.core.security import (
    csrf_matches,
    csrf_token_for,
    dummy_hash,
    hash_password,
    hash_token,
    needs_rehash,
    new_session_token,
    verify_password,
)


@pytest.fixture
def cheap() -> Settings:
    return Settings(argon2_time_cost=1, argon2_memory_kib=8192, argon2_parallelism=1)


def test_hash_is_argon2id_and_verifies(cheap: Settings) -> None:
    stored = hash_password("Correct-Horse-9", cheap)
    assert stored.startswith("$argon2id$")
    assert verify_password(stored, "Correct-Horse-9", cheap)


def test_wrong_password_and_garbage_hash_are_rejected_without_raising(cheap: Settings) -> None:
    stored = hash_password("Correct-Horse-9", cheap)
    assert not verify_password(stored, "wrong", cheap)
    assert not verify_password("not-a-hash", "Correct-Horse-9", cheap)
    assert not verify_password("", "", cheap)


def test_hashes_are_salted(cheap: Settings) -> None:
    assert hash_password("same-password-1", cheap) != hash_password("same-password-1", cheap)


def test_rehash_detected_when_parameters_get_stronger(cheap: Settings) -> None:
    stored = hash_password("Correct-Horse-9", cheap)
    stronger = Settings(argon2_time_cost=2, argon2_memory_kib=8192, argon2_parallelism=1)
    assert not needs_rehash(stored, cheap)
    assert needs_rehash(stored, stronger)


def test_dummy_hash_never_matches_real_input(cheap: Settings) -> None:
    assert not verify_password(dummy_hash(cheap), "anything", cheap)


def test_session_tokens_are_unique_and_long() -> None:
    tokens = {new_session_token() for _ in range(200)}
    assert len(tokens) == 200
    assert all(len(t) >= 43 for t in tokens)  # 256 bits, url-safe base64


def test_token_hash_is_stable_and_not_the_token() -> None:
    token = new_session_token()
    assert hash_token(token) == hash_token(token)
    assert hash_token(token) != token
    assert len(hash_token(token)) == 64


def test_csrf_token_is_bound_to_the_session(cheap: Settings) -> None:
    a, b = new_session_token(), new_session_token()
    token_a = csrf_token_for(a, cheap)
    assert csrf_matches(a, token_a, cheap)
    assert not csrf_matches(b, token_a, cheap)


@pytest.mark.parametrize("supplied", [None, "", "deadbeef", "x" * 64])
def test_csrf_rejects_missing_or_wrong_token(cheap: Settings, supplied: str | None) -> None:
    assert not csrf_matches(new_session_token(), supplied, cheap)


def test_csrf_depends_on_the_server_secret(cheap: Settings) -> None:
    other = Settings(secret_key="another-secret-key-0123456789-abcdefghijkl")  # type: ignore[arg-type]
    token = new_session_token()
    assert csrf_token_for(token, cheap) != csrf_token_for(token, other)
