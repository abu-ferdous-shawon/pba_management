"""Password hashing (argon2id), session tokens and CSRF tokens."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import Settings


@lru_cache
def _hasher(time_cost: int, memory_kib: int, parallelism: int) -> PasswordHasher:
    # PasswordHasher defaults to argon2id.
    return PasswordHasher(time_cost=time_cost, memory_cost=memory_kib, parallelism=parallelism)


def _for(settings: Settings) -> PasswordHasher:
    return _hasher(
        settings.argon2_time_cost, settings.argon2_memory_kib, settings.argon2_parallelism
    )


def hash_password(plain: str, settings: Settings) -> str:
    """Hash a password with argon2id."""
    return _for(settings).hash(plain)


def verify_password(stored_hash: str, plain: str, settings: Settings) -> bool:
    """Constant-time password check; never raises on a bad hash or mismatch."""
    try:
        return _for(settings).verify(stored_hash, plain)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str, settings: Settings) -> bool:
    """True when the stored hash uses weaker parameters than the current settings."""
    return _for(settings).check_needs_rehash(stored_hash)


def dummy_hash(settings: Settings) -> str:
    """A throwaway hash used to equalise timing when the username does not exist."""
    return hash_password("timing-equaliser-not-a-real-password", settings)


def new_session_token() -> str:
    """Opaque 256-bit random session token."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Only the SHA-256 of a session token is stored, so a DB leak cannot hijack sessions."""
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token_for(session_token: str, settings: Settings) -> str:
    """CSRF token bound to one session: HMAC(secret, session token)."""
    key = settings.secret_key.get_secret_value().encode()
    return hmac.new(key, b"csrf:" + session_token.encode(), hashlib.sha256).hexdigest()


def csrf_matches(session_token: str, supplied: str | None, settings: Settings) -> bool:
    """Constant-time comparison of a supplied CSRF token."""
    if not supplied:
        return False
    return hmac.compare_digest(csrf_token_for(session_token, settings), supplied)
