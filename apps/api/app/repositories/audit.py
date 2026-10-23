"""Bound SQL for the append-only `audit_events` table (ADR-0014).

No authorisation lives here. Callers pass verified principal data; details are
small structured facts (codes, versions, states) and never document contents,
tokens or personal data beyond the actor's subject.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True, slots=True)
class AuditRow:
    occurred_at: datetime
    actor_subject: str
    action: str
    outcome: str
    resource_type: str
    resource_id: UUID | None
    details: dict[str, Any]


async def insert_audit_event(
    session: AsyncSession,
    *,
    correlation_id: str | None,
    actor_subject: str,
    actor_roles: list[str],
    action: str,
    outcome: str,
    resource_type: str,
    resource_id: UUID | None,
    application_id: UUID | None,
    details: dict[str, Any],
) -> None:
    await session.execute(
        text(
            """
            INSERT INTO audit_events
                (correlation_id, actor_subject, actor_roles, action, outcome, resource_type,
                 resource_id, application_id, details)
            VALUES (:correlation, :actor, CAST(:roles AS text[]), :action, :outcome, :rtype,
                    CAST(:rid AS uuid), CAST(:app AS uuid), CAST(:details AS jsonb))
            """
        ),
        {
            "correlation": correlation_id,
            "actor": actor_subject,
            "roles": actor_roles,
            "action": action,
            "outcome": outcome,
            "rtype": resource_type,
            "rid": str(resource_id) if resource_id else None,
            "app": str(application_id) if application_id else None,
            "details": json.dumps(details, default=str),
        },
    )


async def list_for_application(
    session: AsyncSession, application_id: UUID, *, limit: int = 200
) -> list[AuditRow]:
    rows = await session.execute(
        text(
            """
            SELECT occurred_at, actor_subject, action, outcome, resource_type, resource_id, details
              FROM audit_events
             WHERE application_id = CAST(:app AS uuid)
             ORDER BY occurred_at, id
             LIMIT :limit
            """
        ),
        {"app": str(application_id), "limit": limit},
    )
    return [
        AuditRow(
            occurred_at=r.occurred_at,
            actor_subject=r.actor_subject,
            action=r.action,
            outcome=r.outcome,
            resource_type=r.resource_type,
            resource_id=r.resource_id,
            details=r.details or {},
        )
        for r in rows
    ]
