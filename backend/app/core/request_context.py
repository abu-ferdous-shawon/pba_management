"""Per-request context (request id) shared by logging and error handling."""

from __future__ import annotations

import re
from contextvars import ContextVar

_request_id: ContextVar[str] = ContextVar("request_id", default="-")
_VALID_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def get_request_id() -> str:
    """Return the id of the request being handled (``-`` outside a request)."""
    return _request_id.get()


def set_request_id(value: str) -> None:
    """Bind a request id to the current context."""
    _request_id.set(value)


def is_valid_request_id(value: str | None) -> bool:
    """Accept a client/proxy supplied id only if it is short and harmless."""
    return bool(value and _VALID_ID.match(value))
