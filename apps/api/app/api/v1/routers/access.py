"""PR2-M1 identity administration, audit read and registry summary routes.

Every route is behind the audited permission guard (`app.authz.guards`); the service
then applies jurisdiction, separation of duties (no self-administration) and the role
ceiling, and audits each change with its previous and new state. Keycloak is changed
only server-side, by the API's service-account client; no route returns a credential.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.guards import permission_guard
from app.core.config import Settings, get_settings
from app.core.security import Principal
from app.db.session import get_session
from app.repositories import identity as repo
from app.schemas.identity import (
    AccountDetailResponse,
    AccountRegisterRequest,
    AccountStatus,
    AccountStatusRequest,
    AuditEventSearchItem,
    AuditEventSearchResponse,
    CountItem,
    CreatedResponse,
    DirectoryItemResponse,
    DirectoryResponse,
    EndRequest,
    GrantCreateRequest,
    GrantResponse,
    MembershipCreateRequest,
    MembershipResponse,
    MembershipRole,
    OrganizationListResponse,
    OrganizationResponse,
    ReferenceGeographyResponse,
    RegistrySummaryResponse,
    RoleChangeRequest,
    RoleChangeResponse,
    ScopeCreateRequest,
    ScopeRequestModel,
    ScopeResponseModel,
)
from app.services import compliance
from app.services import identity_admin as service
from app.services.authorization import ROLE_BASELINE, ROLE_CEILING, ROLE_GRANTABLE, Capability

router = APIRouter(prefix="/api/v1", tags=["identity-administration"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]

_AUTH_RESPONSES: dict[int | str, dict[str, str]] = {
    401: {"description": "Not authenticated."},
    403: {"description": "Permission missing, outside jurisdiction, or self-administration."},
}
_WRITE_RESPONSES: dict[int | str, dict[str, str]] = {
    **_AUTH_RESPONSES,
    404: {"description": "No such account, membership, scope, grant or organization."},
    409: {"description": "Stale version, duplicate, or already ended/revoked."},
    422: {"description": "Invalid role, scope, permission or reason."},
    503: {"description": "Keycloak administration unavailable (no change was made)."},
}

OrganizationViewer = Annotated[
    Principal,
    Depends(permission_guard("ORGANIZATIONS_VIEWED", "ORGANIZATION", Capability.ORGANIZATION_VIEW)),
]
DirectoryViewer = Annotated[
    Principal,
    Depends(permission_guard("USER_DIRECTORY_VIEWED", "USER_ACCOUNT", Capability.USER_VIEW)),
]
AccountManager = Annotated[
    Principal,
    Depends(
        permission_guard(
            "USER_ACCOUNT_MANAGED", "USER_ACCOUNT", Capability.USER_MANAGE, national_only=True
        )
    ),
]
RoleManager = Annotated[
    Principal,
    Depends(
        permission_guard(
            "USER_ROLE_MANAGED", "USER_ACCOUNT", Capability.ROLE_MANAGE, national_only=True
        )
    ),
]
MembershipManager = Annotated[
    Principal,
    Depends(
        permission_guard("USER_MEMBERSHIP_MANAGED", "USER_MEMBERSHIP", Capability.MEMBERSHIP_MANAGE)
    ),
]
GrantManager = Annotated[
    Principal,
    Depends(
        permission_guard(
            "PERMISSION_GRANT_MANAGED",
            "PERMISSION_GRANT",
            Capability.GRANT_MANAGE,
            national_only=True,
        )
    ),
]
AuditReader = Annotated[
    Principal,
    Depends(permission_guard("AUDIT_LOG_SEARCHED", "AUDIT_LOG", *compliance.AUDIT_PERMISSIONS)),
]
ReportReader = Annotated[
    Principal, Depends(permission_guard("REPORT_VIEWED", "REPORT", *compliance.REPORT_PERMISSIONS))
]


def _organization(o: repo.OrganizationRow) -> OrganizationResponse:
    return OrganizationResponse(
        id=o.id,
        code=o.code,
        name=o.name,
        organizationType=o.organization_type,
        districtCode=o.district_code,
        isActive=o.is_active,
    )


def _scope_request(s: ScopeRequestModel) -> service.ScopeRequest:
    return service.ScopeRequest(
        level=s.level,
        district_id=s.district_id,
        administrative_area_id=s.administrative_area_id,
        community_id=s.community_id,
    )


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------
@router.get(
    "/admin/organizations",
    response_model=OrganizationListResponse,
    summary="Synthetic registry organizations",
    responses=_AUTH_RESPONSES,
)
async def organizations(
    _p: OrganizationViewer, session: SessionDependency
) -> OrganizationListResponse:
    return OrganizationListResponse(
        items=[_organization(o) for o in await service.list_organizations(session)]
    )


@router.get(
    "/admin/reference/geography",
    response_model=ReferenceGeographyResponse,
    summary="Districts, administrative areas and communities for scope forms",
    responses=_AUTH_RESPONSES,
)
async def geography(
    _p: OrganizationViewer, session: SessionDependency
) -> ReferenceGeographyResponse:
    data = await service.reference_geography(session)
    return ReferenceGeographyResponse(**data)


# ---------------------------------------------------------------------------
# Directory and accounts
# ---------------------------------------------------------------------------
@router.get(
    "/admin/users",
    response_model=DirectoryResponse,
    summary="Staff and user directory, filtered to the caller's jurisdiction",
    responses=_AUTH_RESPONSES,
)
async def directory(
    principal: DirectoryViewer,
    session: SessionDependency,
    q: Annotated[str | None, Query(max_length=64, pattern=r"^[A-Za-z0-9 ._@-]{1,64}$")] = None,
    account_status: Annotated[AccountStatus | None, Query(alias="status")] = None,
    role: Annotated[MembershipRole | None, Query()] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 25,
) -> DirectoryResponse:
    rows, total = await service.directory(
        session,
        principal,
        query=q,
        status_filter=account_status,
        role=role,
        page=page,
        page_size=page_size,
    )
    return DirectoryResponse(
        items=[
            DirectoryItemResponse(
                id=r.id,
                username=r.username,
                displayName=r.display_name,
                accountStatus=r.account_status,
                lastSeenAt=r.last_seen_at,
                membershipRoles=r.roles,
                organizations=r.organizations,
            )
            for r in rows
        ],
        page=page,
        pageSize=page_size,
        total=total,
    )


@router.get(
    "/admin/users/{account_id}",
    response_model=AccountDetailResponse,
    summary="One account with its memberships, scopes, grants and realm roles",
    responses={**_AUTH_RESPONSES, 404: {"description": "No such account."}},
)
async def account_detail(
    account_id: UUID,
    principal: DirectoryViewer,
    session: SessionDependency,
    settings: SettingsDependency,
) -> AccountDetailResponse:
    d = await service.account_detail(session, settings, principal, account_id)
    by_membership_scopes: dict[UUID, list[repo.ScopeDetailRow]] = {}
    for s in d.scopes:
        by_membership_scopes.setdefault(s.membership_id, []).append(s)
    by_membership_grants: dict[UUID, list[repo.GrantDetailRow]] = {}
    for g in d.grants:
        by_membership_grants.setdefault(g.membership_id, []).append(g)
    memberships = []
    for m in d.memberships:
        ceiling = {p.value for p in ROLE_CEILING.get(m.role, frozenset())}
        memberships.append(
            MembershipResponse(
                id=m.id,
                organizationId=m.organization_id,
                organizationCode=m.organization_code,
                organizationName=m.organization_name,
                organizationType=m.organization_type,
                districtCode=m.organization_district_code,
                role=m.role,
                status=m.status,
                reason=m.reason,
                createdBySubject=m.created_by_subject,
                createdAt=m.created_at,
                endedAt=m.ended_at,
                endReason=m.end_reason,
                scopes=[
                    ScopeResponseModel(
                        id=s.id,
                        level=s.scope_level,
                        districtCode=s.district_code,
                        administrativeAreaCode=s.administrative_area_code,
                        communityCode=s.community_code,
                        status=s.status,
                        reason=s.reason,
                        createdBySubject=s.created_by_subject,
                        createdAt=s.created_at,
                        revokedAt=s.revoked_at,
                        revokeReason=s.revoke_reason,
                    )
                    for s in by_membership_scopes.get(m.id, [])
                ],
                grants=[
                    GrantResponse(
                        id=g.id,
                        permission=g.permission,
                        status=g.status,
                        reason=g.reason,
                        grantedBySubject=g.granted_by_subject,
                        grantedAt=g.granted_at,
                        revokedAt=g.revoked_at,
                        revokeReason=g.revoke_reason,
                        effective=g.status == "ACTIVE" and g.permission in ceiling,
                    )
                    for g in by_membership_grants.get(m.id, [])
                ],
                baselinePermissions=sorted(p.value for p in ROLE_BASELINE.get(m.role, frozenset())),
                grantablePermissions=sorted(
                    p.value for p in ROLE_GRANTABLE.get(m.role, frozenset())
                ),
            )
        )
    a = d.account
    return AccountDetailResponse(
        id=a.id,
        keycloakSubject=a.keycloak_subject,
        username=a.username,
        displayName=a.display_name,
        accountStatus=a.account_status,
        statusChangedAt=a.status_changed_at,
        statusReason=a.status_reason,
        firstSeenAt=a.first_seen_at,
        lastSeenAt=a.last_seen_at,
        version=a.version,
        keycloakAvailable=d.keycloak_available,
        keycloakEnabled=d.keycloak_enabled,
        realmRoles=d.keycloak_roles,
        memberships=memberships,
        allowedActions=d.allowed_actions,
    )


@router.post(
    "/admin/users/register",
    response_model=CreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create the registry account of an existing Keycloak user",
    responses=_WRITE_RESPONSES,
)
async def register_account(
    body: AccountRegisterRequest,
    principal: AccountManager,
    session: SessionDependency,
    settings: SettingsDependency,
) -> CreatedResponse:
    account = await service.register_account(session, settings, principal, username=body.username)
    return CreatedResponse(id=account.id)


@router.post(
    "/admin/users/{account_id}/status",
    response_model=CreatedResponse,
    summary="Enable or disable an account (registry and Keycloak together)",
    responses=_WRITE_RESPONSES,
)
async def account_status(
    account_id: UUID,
    body: AccountStatusRequest,
    principal: AccountManager,
    session: SessionDependency,
    settings: SettingsDependency,
) -> CreatedResponse:
    account = await service.set_account_status(
        session,
        settings,
        principal,
        account_id,
        new_status=body.status,
        reason=body.reason,
        expected_version=body.expected_version,
    )
    return CreatedResponse(id=account.id)


@router.post(
    "/admin/users/{account_id}/roles",
    response_model=RoleChangeResponse,
    summary="Assign or remove one of the six realm roles",
    responses=_WRITE_RESPONSES,
)
async def role_change(
    account_id: UUID,
    body: RoleChangeRequest,
    principal: RoleManager,
    session: SessionDependency,
    settings: SettingsDependency,
) -> RoleChangeResponse:
    roles = await service.change_role(
        session,
        settings,
        principal,
        account_id,
        role=body.role,
        operation=body.operation,
        reason=body.reason,
    )
    return RoleChangeResponse(realmRoles=roles)


# ---------------------------------------------------------------------------
# Memberships, scopes and grants
# ---------------------------------------------------------------------------
@router.post(
    "/admin/users/{account_id}/memberships",
    response_model=CreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a membership with its jurisdiction scopes",
    responses=_WRITE_RESPONSES,
)
async def add_membership(
    account_id: UUID,
    body: MembershipCreateRequest,
    principal: MembershipManager,
    session: SessionDependency,
    settings: SettingsDependency,
) -> CreatedResponse:
    membership_id = await service.add_membership(
        session,
        settings,
        principal,
        account_id,
        organization_id=body.organization_id,
        role=body.role,
        scopes=[_scope_request(s) for s in body.scopes],
        reason=body.reason,
    )
    return CreatedResponse(id=membership_id)


@router.post(
    "/admin/memberships/{membership_id}/end",
    response_model=CreatedResponse,
    summary="End a membership (its scopes and grants are revoked)",
    responses=_WRITE_RESPONSES,
)
async def end_membership(
    membership_id: UUID,
    body: EndRequest,
    principal: MembershipManager,
    session: SessionDependency,
) -> CreatedResponse:
    await service.end_membership(session, principal, membership_id, reason=body.reason)
    return CreatedResponse(id=membership_id)


@router.post(
    "/admin/memberships/{membership_id}/scopes",
    response_model=CreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a jurisdiction scope",
    responses=_WRITE_RESPONSES,
)
async def add_scope(
    membership_id: UUID,
    body: ScopeCreateRequest,
    principal: MembershipManager,
    session: SessionDependency,
) -> CreatedResponse:
    scope_id = await service.add_scope(
        session, principal, membership_id, scope=_scope_request(body.scope), reason=body.reason
    )
    return CreatedResponse(id=scope_id)


@router.post(
    "/admin/scopes/{scope_id}/revoke",
    response_model=CreatedResponse,
    summary="Revoke a jurisdiction scope",
    responses=_WRITE_RESPONSES,
)
async def revoke_scope(
    scope_id: UUID, body: EndRequest, principal: MembershipManager, session: SessionDependency
) -> CreatedResponse:
    await service.revoke_scope(session, principal, scope_id, reason=body.reason)
    return CreatedResponse(id=scope_id)


@router.post(
    "/admin/memberships/{membership_id}/grants",
    response_model=CreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Grant a permission within the role ceiling",
    responses=_WRITE_RESPONSES,
)
async def grant_permission(
    membership_id: UUID,
    body: GrantCreateRequest,
    principal: GrantManager,
    session: SessionDependency,
) -> CreatedResponse:
    grant_id = await service.grant_permission(
        session, principal, membership_id, permission=body.permission, reason=body.reason
    )
    return CreatedResponse(id=grant_id)


@router.post(
    "/admin/grants/{grant_id}/revoke",
    response_model=CreatedResponse,
    summary="Revoke a permission grant",
    responses=_WRITE_RESPONSES,
)
async def revoke_grant(
    grant_id: UUID, body: EndRequest, principal: GrantManager, session: SessionDependency
) -> CreatedResponse:
    await service.revoke_grant(session, principal, grant_id, reason=body.reason)
    return CreatedResponse(id=grant_id)


# ---------------------------------------------------------------------------
# Compliance: audit read API and registry summary
# ---------------------------------------------------------------------------
@router.get(
    "/compliance/audit-events",
    response_model=AuditEventSearchResponse,
    summary="Search the audit trail within the caller's jurisdiction",
    responses=_AUTH_RESPONSES,
)
async def audit_events(
    principal: AuditReader,
    session: SessionDependency,
    action: Annotated[str | None, Query(pattern=r"^[A-Z][A-Z_]{2,63}$")] = None,
    outcome: Annotated[
        str | None,
        Query(pattern=r"^(SUCCESS|DENIED|CONFLICT|REPLAYED|PRECONDITION_FAILED|FAILED)$"),
    ] = None,
    resource_type: Annotated[
        str | None, Query(alias="resourceType", pattern=r"^[A-Z][A-Z_]{2,40}$")
    ] = None,
    district_code: Annotated[
        str | None, Query(alias="districtCode", pattern=r"^[A-Z]{2,6}$")
    ] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 25,
) -> AuditEventSearchResponse:
    rows, total = await compliance.search_audit(
        session,
        principal,
        action=action,
        outcome=outcome,
        resource_type=resource_type,
        district_code=district_code,
        page=page,
        page_size=page_size,
    )
    return AuditEventSearchResponse(
        items=[
            AuditEventSearchItem(
                id=r.id,
                occurredAt=r.occurred_at,
                correlationId=r.correlation_id,
                actorSubject=r.actor_subject,
                actorRoles=r.actor_roles,
                actorPermission=r.actor_permission,
                action=r.action,
                outcome=r.outcome,
                resourceType=r.resource_type,
                resourceId=r.resource_id,
                applicationId=r.application_id,
                districtCode=r.district_code,
                previousState=r.previous_state,
                newState=r.new_state,
                details=r.details,
            )
            for r in rows
        ],
        page=page,
        pageSize=page_size,
        total=total,
    )


@router.get(
    "/compliance/registry-summary",
    response_model=RegistrySummaryResponse,
    summary="Counts by district and status within the caller's jurisdiction",
    responses=_AUTH_RESPONSES,
)
async def registry_summary(
    principal: ReportReader, session: SessionDependency
) -> RegistrySummaryResponse:
    data = await compliance.registry_summary(session, principal)

    def items(key: str) -> list[CountItem]:
        return [
            CountItem(districtCode=r.district_code, status=r.status, count=r.count)
            for r in data[key]
        ]

    return RegistrySummaryResponse(
        applications=items("applications"),
        parcels=items("parcels"),
        transfers=items("transfers"),
        certificates=items("certificates"),
    )
