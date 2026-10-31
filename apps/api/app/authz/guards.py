"""Audited permission + jurisdiction guards for staff endpoints (ADR-0018, ADR-0019).

`permission_guard` is the single enforcement entry point for every staff route:

1. A disabled account is refused (`account_disabled`).
2. The caller must hold the permission (any-of, or all-of) in some scope.
3. If the route addresses a resource (the first UUID path parameter), its jurisdiction
   is resolved from PostgreSQL and must be covered by the scope of the permission
   (for all-of: of every permission). Otherwise `outside_jurisdiction`.
   A resource that does not exist is left to the endpoint, which answers 404.
4. A national-only route requires the permission to be held with NATIONAL scope.

Every refusal writes a `DENIED` audit row (outside the request transaction) with the
permission and, when known, the resolved district. Client input can neither add a
permission nor move a resource.
"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import Jurisdiction
from app.authz.resolver import ResourceKind, resolve
from app.core.logging import get_logger
from app.core.security import (
    AccountDisabledError,
    AuthorizationError,
    CurrentPrincipal,
    OutsideJurisdictionError,
    Principal,
)
from app.db.session import get_session
from app.services import audit
from app.services.authorization import Capability

logger = get_logger(__name__)

SessionDep = Annotated[AsyncSession, Depends(get_session)]

#: Which resource an audit resource type addresses through its first path UUID.
KIND_BY_RESOURCE_TYPE: dict[str, ResourceKind] = {
    "APPLICATION": ResourceKind.APPLICATION,
    "DOCUMENT": ResourceKind.APPLICATION,
    "SURVEY": ResourceKind.SURVEY,
    "SURVEY_PHOTO": ResourceKind.SURVEY,
    "PARCEL": ResourceKind.PARCEL,
    "OWNERSHIP": ResourceKind.PARCEL,
    "REGISTRATION_ANCHOR": ResourceKind.PARCEL,
    "BLOCKCHAIN": ResourceKind.PARCEL,
    "CERTIFICATE": ResourceKind.CERTIFICATE,
    "OWNERSHIP_TRANSFER": ResourceKind.TRANSFER,
    # PR2-M2: member, representative and consent routes are addressed through their group
    # (the group id is the first path UUID); restriction routes pass `kind=` explicitly.
    "LANDHOLDING_GROUP": ResourceKind.LANDHOLDING_GROUP,
    "GROUP_MEMBER": ResourceKind.LANDHOLDING_GROUP,
    "GROUP_REPRESENTATIVE": ResourceKind.LANDHOLDING_GROUP,
    "GROUP_CONSENT": ResourceKind.LANDHOLDING_GROUP,
    "LAND_RIGHT": ResourceKind.LAND_RIGHT,
    "PARCEL_CLASSIFICATION": ResourceKind.PARCEL,
    # PR2-M3: survey QA routes address the survey by its id.
    "SURVEY_QA": ResourceKind.SURVEY,
    "RESURVEY_CASE": ResourceKind.RESURVEY_CASE,
    "BOUNDARY_CORRECTION": ResourceKind.BOUNDARY_CORRECTION,
    "FIELD_EVIDENCE": ResourceKind.FIELD_EVIDENCE,
}


def path_resource_id(request: Request) -> UUID | None:
    """The first UUID-shaped path parameter (the addressed resource), if any."""
    for value in request.path_params.values():
        try:
            return UUID(str(value))
        except ValueError:
            continue
    return None


def permission_guard(
    action: str,
    resource_type: str,
    *required: Capability,
    all_of: bool = False,
    national_only: bool = False,
    kind: ResourceKind | None = None,
) -> Any:
    """Build an audited guard. See the module docstring for the order of checks."""
    if not required:
        raise ValueError("permission_guard() needs at least one permission.")
    allowed = tuple(c.value for c in required)
    resource_kind = kind if kind is not None else KIND_BY_RESOURCE_TYPE.get(resource_type)

    async def _deny(
        request: Request,
        principal: Principal,
        session: AsyncSession,
        error: AuthorizationError,
        resource_id: UUID | None,
        where: Jurisdiction | None,
        reason: str,
    ) -> None:
        logger.warning(
            "authorization_denied",
            path=request.url.path,
            method=request.method,
            subject=principal.subject,
            reason=reason,
            required_capabilities=sorted(allowed),
        )
        await audit.record_outside(
            session,
            principal,
            action,
            "DENIED",
            resource_type,
            resource_id,
            # No FK: a guessed id is recorded as-is, never resolved or echoed.
            resource_id if resource_type == "APPLICATION" else None,
            {"requiredCapabilities": sorted(allowed), "method": request.method, "reason": reason},
            permission=allowed[0],
            district_id=where.district_id if where is not None else None,
        )
        raise error

    async def _guard(
        request: Request, principal: CurrentPrincipal, session: SessionDep
    ) -> Principal:
        ctx = principal.authz
        resource_id = path_resource_id(request) if resource_kind is not None else None
        if ctx.disabled:
            await _deny(
                request,
                principal,
                session,
                AccountDisabledError("This account is disabled."),
                resource_id,
                None,
                "account_disabled",
            )
        held = [p for p in allowed if ctx.has(p)]
        permitted = len(held) == len(allowed) if all_of else bool(held)
        if not permitted:
            await _deny(
                request,
                principal,
                session,
                AuthorizationError(
                    "Your role does not permit this action.",
                    details={"requiredCapabilities": sorted(allowed)},
                ),
                resource_id,
                None,
                "permission_missing",
            )
        if national_only:
            national = [p for p in held if ctx.scope_for(p).national]
            if (len(national) != len(allowed)) if all_of else not national:
                await _deny(
                    request,
                    principal,
                    session,
                    OutsideJurisdictionError("This record is outside your jurisdiction."),
                    resource_id,
                    None,
                    "national_scope_required",
                )
        if resource_kind is not None and resource_id is not None:
            where = await resolve(session, resource_kind, resource_id)
            if where is not None:
                covering = [p for p in held if ctx.covers(p, where)]
                ok = len(covering) == len(allowed) if all_of else bool(covering)
                if not ok:
                    await _deny(
                        request,
                        principal,
                        session,
                        OutsideJurisdictionError("This record is outside your jurisdiction."),
                        resource_id,
                        where,
                        "outside_jurisdiction",
                    )
        return principal

    return _guard


def require_resource_scope(
    principal: Principal, permission: Capability, where: Jurisdiction
) -> None:
    """Raise unless `permission` covers `where`. For body-addressed operations.

    The caller audits the refusal (it knows its action name and resource).
    """
    if principal.authz.disabled:
        raise AccountDisabledError("This account is disabled.")
    if not principal.authz.covers(permission, where):
        raise OutsideJurisdictionError("This record is outside your jurisdiction.")
