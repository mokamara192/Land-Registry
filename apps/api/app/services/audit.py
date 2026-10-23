"""Domain audit events for PR1-M6 officer actions (ADR-0014).

Two write paths, deliberately:

* `record` writes inside the caller's transaction, so a successful decision and
  its audit row commit or roll back together.
* `record_outside` writes in a fresh transaction after the caller's transaction
  has rolled back, so denied, conflicting and failed attempts are still recorded
  even though the attempted change was not. A failure to write that row is
  logged and never masks the original error.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.core.logging import correlation_id_var, get_logger
from app.core.security import Principal
from app.repositories import audit as repo

logger = get_logger(__name__)


def outcome_for(exc: DomainError) -> str:
    """Classify a refused attempt for the audit trail."""
    if exc.http_status == 403:
        return "DENIED"
    if exc.http_status == 409:
        return "CONFLICT"
    if exc.http_status == 422:
        return "PRECONDITION_FAILED"
    return "FAILED"


async def record(
    session: AsyncSession,
    principal: Principal,
    action: str,
    outcome: str,
    resource_type: str,
    resource_id: UUID | None = None,
    application_id: UUID | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    await repo.insert_audit_event(
        session,
        correlation_id=correlation_id_var.get(),
        actor_subject=principal.subject,
        actor_roles=sorted(principal.roles),
        action=action,
        outcome=outcome,
        resource_type=resource_type,
        resource_id=resource_id,
        application_id=application_id,
        details=details or {},
    )


async def record_outside(
    session: AsyncSession,
    principal: Principal,
    action: str,
    outcome: str,
    resource_type: str,
    resource_id: UUID | None = None,
    application_id: UUID | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    try:
        if session.in_transaction():
            await session.rollback()
        async with session.begin():
            await record(
                session,
                principal,
                action,
                outcome,
                resource_type,
                resource_id,
                application_id,
                details,
            )
    except Exception as exc:  # pragma: no cover - defensive; must not mask the cause
        logger.error(
            "audit_write_failed",
            action=action,
            outcome=outcome,
            exception_type=type(exc).__name__,
        )
