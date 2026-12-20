"""Audit trail writer. Entries are append-only (enforced again by a database trigger)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import AuditLog
from app.repositories.audit import AuditRepository
from app.services.context import ActorContext

# Keys that must never be written to the audit log, even if a caller passes them.
_FORBIDDEN_KEYS = {"password", "password_hash", "totp_secret", "phone", "token"}


def _scrub(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if data is None:
        return None
    return {k: v for k, v in data.items() if k not in _FORBIDDEN_KEYS}


class AuditService:
    def __init__(self, session: AsyncSession) -> None:
        self.repo = AuditRepository(session)

    def record(
        self,
        ctx: ActorContext,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
    ) -> None:
        """Queue an audit entry in the caller's transaction (it commits or rolls back with it)."""
        self.repo.add(
            AuditLog(
                actor_user_id=ctx.user_id,
                actor_role=ctx.role,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                before=_scrub(before),
                after=_scrub(after),
                request_id=ctx.request_id,
                ip=ctx.ip,
            )
        )
