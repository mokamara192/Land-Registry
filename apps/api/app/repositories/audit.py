"""Bound SQL for the append-only `audit_events` table (ADR-0014, ADR-0029).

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

from app.authz.context import ScopeSet, scope_sql


@dataclass(frozen=True, slots=True)
class AuditRow:
    occurred_at: datetime
    actor_subject: str
    action: str
    outcome: str
    resource_type: str
    resource_id: UUID | None
    details: dict[str, Any]


@dataclass(frozen=True, slots=True)
class AuditSearchRow:
    id: UUID
    occurred_at: datetime
    correlation_id: str | None
    actor_subject: str
    actor_roles: list[str]
    actor_permission: str | None
    action: str
    outcome: str
    resource_type: str
    resource_id: UUID | None
    application_id: UUID | None
    district_code: str | None
    previous_state: dict[str, Any] | None
    new_state: dict[str, Any] | None
    details: dict[str, Any]


def _json(value: dict[str, Any] | None) -> str | None:
    return None if value is None else json.dumps(value, default=str)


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
    actor_user_id: UUID | None = None,
    actor_organization_id: UUID | None = None,
    actor_permission: str | None = None,
    jurisdiction_district_id: UUID | None = None,
    previous_state: dict[str, Any] | None = None,
    new_state: dict[str, Any] | None = None,
) -> None:
    await session.execute(
        text(
            """
            INSERT INTO audit_events
                (correlation_id, actor_subject, actor_roles, action, outcome, resource_type,
                 resource_id, application_id, details, actor_user_id, actor_organization_id,
                 actor_permission, jurisdiction_district_id, previous_state, new_state)
            VALUES (:correlation, :actor, CAST(:roles AS text[]), :action, :outcome, :rtype,
                    CAST(:rid AS uuid), CAST(:app AS uuid), CAST(:details AS jsonb),
                    CAST(:user_id AS uuid), CAST(:org_id AS uuid), :permission,
                    CAST(:district AS uuid), CAST(:prev AS jsonb), CAST(:new AS jsonb))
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
            "user_id": str(actor_user_id) if actor_user_id else None,
            "org_id": str(actor_organization_id) if actor_organization_id else None,
            "permission": actor_permission,
            "district": str(jurisdiction_district_id) if jurisdiction_district_id else None,
            "prev": _json(previous_state),
            "new": _json(new_state),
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


# A PR1 row has no resolved district: it takes its application's district, else it is
# national-only (an empty district matches no geographic scope; national admits all).
_SEARCH_FROM = f"""
      FROM audit_events e
      LEFT JOIN registration_applications a ON a.id = e.application_id
      LEFT JOIN districts d ON d.id = COALESCE(e.jurisdiction_district_id, a.district_id)
      LEFT JOIN communities c ON c.id = a.community_id
     WHERE {
    scope_sql(
        "COALESCE(e.jurisdiction_district_id, a.district_id)",
        "a.community_id",
        "c.administrative_area_id",
    )
}
       AND (CAST(:action AS text) IS NULL OR e.action = CAST(:action AS text))
       AND (CAST(:outcome AS text) IS NULL OR e.outcome = CAST(:outcome AS text))
       AND (CAST(:rtype AS text) IS NULL OR e.resource_type = CAST(:rtype AS text))
       AND (CAST(:district_code AS text) IS NULL OR d.code = CAST(:district_code AS text))
"""


async def search(
    session: AsyncSession,
    scope: ScopeSet,
    *,
    action: str | None,
    outcome: str | None,
    resource_type: str | None,
    district_code: str | None,
    page: int,
    page_size: int,
) -> tuple[list[AuditSearchRow], int]:
    """Scope-filtered audit search, newest first. The scope is applied inside SQL."""
    params: dict[str, Any] = {
        **scope.sql_params(),
        "action": action,
        "outcome": outcome,
        "rtype": resource_type,
        "district_code": district_code,
    }
    total = (await session.execute(text("SELECT count(*) " + _SEARCH_FROM), params)).scalar_one()
    rows = await session.execute(
        text(
            """
            SELECT e.id, e.occurred_at, e.correlation_id, e.actor_subject, e.actor_roles,
                   e.actor_permission, e.action, e.outcome, e.resource_type, e.resource_id,
                   e.application_id, d.code AS district_code, e.previous_state, e.new_state,
                   e.details
            """
            + _SEARCH_FROM
            + " ORDER BY e.occurred_at DESC, e.id DESC LIMIT :limit OFFSET :offset"
        ),
        {**params, "limit": page_size, "offset": (page - 1) * page_size},
    )
    return [
        AuditSearchRow(
            id=r.id,
            occurred_at=r.occurred_at,
            correlation_id=r.correlation_id,
            actor_subject=r.actor_subject,
            actor_roles=list(r.actor_roles or []),
            actor_permission=r.actor_permission,
            action=r.action,
            outcome=r.outcome,
            resource_type=r.resource_type,
            resource_id=r.resource_id,
            application_id=r.application_id,
            district_code=r.district_code,
            previous_state=r.previous_state,
            new_state=r.new_state,
            details=r.details or {},
        )
        for r in rows
    ], total
