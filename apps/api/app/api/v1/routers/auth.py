"""Identity, permission and scope endpoints (PR1-M2; PR2-M1 authorization model).

`/me` and the `/scope` endpoints are what the web and mobile clients call to decide
what to render. They are not placeholders: the business endpoints sit behind the same
permission guards.

Authorisation rule (PR2-M1, ADR-0018): **every non-public endpoint declares an explicit
permission guard**, and permissions come from the caller's authorization context
(verified realm role plus active memberships, scopes and grants in PostgreSQL). Access
is never decided by role alone. A missing guard is a defect, not a default.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.authz.context import ScopeSet
from app.core.config import Settings, get_settings
from app.core.security import CurrentPrincipal, Principal, require_capability
from app.schemas.auth import AuthConfigResponse, PrincipalResponse, ScopeResponse
from app.schemas.identity import MembershipSummaryResponse
from app.services.authorization import (
    Capability,
    application_roles_of,
    primary_role_of,
)

router = APIRouter(prefix="/api/v1", tags=["authentication"])

SettingsDependency = Annotated[Settings, Depends(get_settings)]


# ---------------------------------------------------------------------------
# Public: OIDC parameters needed to begin a login
# ---------------------------------------------------------------------------
@router.get(
    "/auth/config",
    response_model=AuthConfigResponse,
    summary="Public OIDC configuration",
    description=(
        "Parameters a client needs to start an Authorization Code + PKCE login. "
        "Unauthenticated by necessity. Contains no client secret."
    ),
)
async def auth_config(settings: SettingsDependency) -> AuthConfigResponse:
    return AuthConfigResponse(
        issuer=settings.keycloak_issuer,
        authorizationEndpoint=settings.keycloak_authorization_url,
        tokenEndpoint=settings.keycloak_token_url,
        endSessionEndpoint=settings.keycloak_end_session_url,
        realm=settings.keycloak_realm,
        mobileClientId=settings.keycloak_mobile_client_id,
        apiAudience=settings.keycloak_api_audience,
        scopes=["openid", "profile", "email"],
        pkceRequired=True,
    )


def _scope_labels(scope: ScopeSet, codes: dict[str, str]) -> list[str]:
    labels: list[str] = []
    if scope.national:
        labels.append("NATIONAL")
    labels += sorted(f"DISTRICT:{codes.get(str(d), str(d))}" for d in scope.districts)
    labels += sorted(f"ADMIN_AREA:{a}" for _, a in scope.areas)
    labels += sorted(f"COMMUNITY:{c}" for _, c in scope.communities)
    return labels


# ---------------------------------------------------------------------------
# Authenticated: who am I, and what may I do
# ---------------------------------------------------------------------------
@router.get(
    "/me",
    response_model=PrincipalResponse,
    summary="Current user, roles, effective permissions and memberships",
    description=(
        "Requires a valid bearer token. Returns the authenticated identity, its realm roles "
        "and the permissions its authorization context grants (role baseline through active "
        "memberships and scopes, plus grants within the role ceiling). A user with no "
        "application role, a staff role without a membership, or a disabled account receives "
        "an empty permission list: authentication alone grants nothing."
    ),
    responses={
        401: {"description": "Missing, malformed, expired or otherwise invalid token."},
    },
)
async def current_user(principal: CurrentPrincipal) -> PrincipalResponse:
    app_roles = application_roles_of(principal.roles)
    ctx = principal.authz
    district_codes = ctx.district_codes
    return PrincipalResponse(
        subject=principal.subject,
        username=principal.username,
        email=principal.email,
        fullName=principal.full_name,
        roles=sorted(app_roles),
        primaryRole=primary_role_of(app_roles),
        capabilities=sorted(principal.permissions),
        clientId=principal.client_id,
        accountStatus=ctx.account_status,
        memberships=[
            MembershipSummaryResponse(
                organizationCode=m.organization_code,
                organizationType=m.organization_type,
                role=m.role,
                scopes=_scope_labels(m.scopes, district_codes),
            )
            for m in ctx.memberships
        ],
    )


# ---------------------------------------------------------------------------
# Areas
#
# Each area is guarded by a permission, never by role alone. A caller without it
# receives 403, and the denial is logged as a security event.
# ---------------------------------------------------------------------------
def _scope(
    area: str,
    principal: Principal,
    roles_permitted: tuple[str, ...],
    milestone: str,
    note: str,
) -> ScopeResponse:
    return ScopeResponse(
        area=area,
        granted=True,
        rolesPermitted=sorted(roles_permitted),
        capabilities=sorted(principal.permissions),
        availableFromMilestone=milestone,
        note=note,
    )


@router.get(
    "/citizen/scope",
    response_model=ScopeResponse,
    summary="Citizen area (needs application:view_own)",
    responses={401: {"description": "Not authenticated."}, 403: {"description": "Not permitted."}},
)
async def citizen_scope(
    principal: Annotated[
        Principal, Depends(require_capability(Capability.APPLICATION_VIEW_OWN.value))
    ],
) -> ScopeResponse:
    return _scope(
        "citizen",
        principal,
        ("citizen",),
        "PR1-M4",
        "Land registration applications, documents, certificates and transfers.",
    )


@router.get(
    "/surveyor/scope",
    response_model=ScopeResponse,
    summary="Surveyor area (needs survey:view_assigned)",
    responses={401: {"description": "Not authenticated."}, 403: {"description": "Not permitted."}},
)
async def surveyor_scope(
    principal: Annotated[
        Principal, Depends(require_capability(Capability.SURVEY_VIEW_ASSIGNED.value))
    ],
) -> ScopeResponse:
    return _scope(
        "surveyor",
        principal,
        ("surveyor",),
        "PR1-M5",
        "Assigned surveys, offline GPS capture and sync.",
    )


@router.get(
    "/officer/scope",
    response_model=ScopeResponse,
    summary="Officer area (needs application:review in an active membership)",
    responses={401: {"description": "Not authenticated."}, 403: {"description": "Not permitted."}},
)
async def officer_scope(
    principal: Annotated[
        Principal, Depends(require_capability(Capability.APPLICATION_REVIEW.value))
    ],
) -> ScopeResponse:
    return _scope(
        "officer",
        principal,
        ("land_officer", "district_admin"),
        "PR1-M6",
        (
            "Review queue, survey assignment, GIS map and approval. From PR2-M1 every officer "
            "action is limited to the jurisdiction of the caller's memberships, read from the "
            "registry, never from a token claim."
        ),
    )


@router.get(
    "/admin/scope",
    response_model=ScopeResponse,
    summary="Administration area (needs user:manage with national scope)",
    responses={401: {"description": "Not authenticated."}, 403: {"description": "Not permitted."}},
)
async def admin_scope(
    principal: Annotated[Principal, Depends(require_capability(Capability.USER_MANAGE.value))],
) -> ScopeResponse:
    return _scope(
        "admin",
        principal,
        ("national_admin",),
        "PR2-M1",
        "User, role, membership, jurisdiction and grant administration; ledger status.",
    )
