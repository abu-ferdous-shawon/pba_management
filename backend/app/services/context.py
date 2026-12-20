"""Who is acting, and from where. Passed into services so they can write audit entries."""

from __future__ import annotations

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class ActorContext:
    """The acting user (None for anonymous actions such as a failed login) and request info."""

    user_id: uuid.UUID | None
    role: str | None
    request_id: str
    ip: str | None
