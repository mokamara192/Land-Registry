"""Audit read API and registry summary for compliance and oversight users (PR2-M1).

Access is by permission, filtered by the scope behind it (ADR-0029 item 4, M1 part):

* audit search: `audit:read` (legal/finance/compliance grant), `audit:view_district`
  (district/community officer) or `audit:view_national` (national administrator);
* registry summary: `report:read`, `district:report_view` or `report:view_national`.

Both are read-only and record that they were used (an `AUDIT_LOG` / `REPORT` audit row),
so compliance access is itself auditable.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import Principal
from app.repositories import audit as audit_repo
from app.repositories import reports as reports_repo
from app.services import audit
from app.services.authorization import Capability

AUDIT_PERMISSIONS = (
    Capability.AUDIT_READ,
    Capability.AUDIT_VIEW_DISTRICT,
    Capability.AUDIT_VIEW_NATIONAL,
)
REPORT_PERMISSIONS = (
    Capability.REPORT_READ,
    Capability.DISTRICT_REPORT_VIEW,
    Capability.REPORT_VIEW_NATIONAL,
)


async def search_audit(
    session: AsyncSession,
    principal: Principal,
    *,
    action: str | None,
    outcome: str | None,
    resource_type: str | None,
    district_code: str | None,
    page: int,
    page_size: int,
) -> tuple[list[audit_repo.AuditSearchRow], int]:
    scope = principal.authz.scope_for(*AUDIT_PERMISSIONS)
    async with session.begin():
        rows, total = await audit_repo.search(
            session,
            scope,
            action=action,
            outcome=outcome,
            resource_type=resource_type,
            district_code=district_code,
            page=page,
            page_size=page_size,
        )
        await audit.record(
            session,
            principal,
            "AUDIT_LOG_SEARCHED",
            "SUCCESS",
            "AUDIT_LOG",
            None,
            details={
                "filters": {
                    "action": action,
                    "outcome": outcome,
                    "resourceType": resource_type,
                    "districtCode": district_code,
                },
                "page": page,
                "returned": len(rows),
            },
            permission=next((p.value for p in AUDIT_PERMISSIONS if principal.authz.has(p)), None),
        )
    return rows, total


async def registry_summary(
    session: AsyncSession, principal: Principal
) -> dict[str, list[reports_repo.CountRow]]:
    scope = principal.authz.scope_for(*REPORT_PERMISSIONS)
    async with session.begin():
        summary = await reports_repo.registry_summary(session, scope)
        await audit.record(
            session,
            principal,
            "REPORT_VIEWED",
            "SUCCESS",
            "REPORT",
            None,
            details={"report": "registry-summary"},
            permission=next((p.value for p in REPORT_PERMISSIONS if principal.authz.has(p)), None),
        )
    return summary
