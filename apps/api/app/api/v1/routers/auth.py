"""Identity, capability and scope endpoints (PR1-M2).

These are the protected endpoints that demonstrate and enforce role-based
access. They are not placeholders: `/me` and the `/scope` endpoints are what the
web and mobile clients call to decide what to render, and the business endpoints
in PR1-M4 onwards are added beneath the same path prefixes behind the same
guards.

Authorisation rule applied here and from now on: **every non-public endpoint
declares an explicit role guard.** A missing guard is a defect, not a default.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.core.security import CurrentPrincipal, Principal, require_roles
from app.schemas.auth import AuthConfigResponse, PrincipalResponse, ScopeResponse
from app.services.authorization import (
    application_roles_of,
    capabilities_for,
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


# ---------------------------------------------------------------------------
# Authenticated: who am I, and what may I do
# ---------------------------------------------------------------------------
@router.get(
    "/me",
    response_model=PrincipalResponse,
    summary="Current user, roles and capabilities",
    description=(
        "Requires a valid bearer token. Returns the authenticated identity and the "
        "capabilities its roles grant. A user holding no application role receives an "
        "empty capability list: authentication alone grants nothing."
    ),
    responses={
        401: {"description": "Missing, malformed, expired or otherwise invalid token."},
    },
)
async def current_user(principal: CurrentPrincipal) -> PrincipalResponse:
    app_roles = application_roles_of(principal.roles)
    return PrincipalResponse(
        subject=principal.subject,
        username=principal.username,
        email=principal.email,
        fullName=principal.full_name,
        roles=sorted(app_roles),
        primaryRole=primary_role_of(app_roles),
        capabilities=sorted(c.value for c in capabilities_for(app_roles)),
        clientId=principal.client_id,
    )


# ---------------------------------------------------------------------------
# Role-scoped areas
#
# Each area is guarded by the roles that may use it. The guards are the point:
# a caller without the role receives 403, and the denial is logged as a
# security event.
# ---------------------------------------------------------------------------
def _scope(
    area: str,
    principal: Principal,
    roles_permitted: tuple[str, ...],
    milestone: str,
    note: str,
) -> ScopeResponse:
    app_roles = application_roles_of(principal.roles)
    return ScopeResponse(
        area=area,
        granted=True,
        rolesPermitted=sorted(roles_permitted),
        capabilities=sorted(c.value for c in capabilities_for(app_roles)),
        availableFromMilestone=milestone,
        note=note,
    )


@router.get(
    "/citizen/scope",
    response_model=ScopeResponse,
    summary="Citizen area (citizen only)",
    responses={401: {"description": "Not authenticated."}, 403: {"description": "Wrong role."}},
)
async def citizen_scope(
    principal: Annotated[Principal, Depends(require_roles("citizen"))],
) -> ScopeResponse:
    return _scope(
        "citizen",
        principal,
        ("citizen",),
        "PR1-M4",
        "Land registration applications, documents and status tracking arrive in PR1-M4.",
    )


@router.get(
    "/surveyor/scope",
    response_model=ScopeResponse,
    summary="Surveyor area (surveyor only)",
    responses={401: {"description": "Not authenticated."}, 403: {"description": "Wrong role."}},
)
async def surveyor_scope(
    principal: Annotated[Principal, Depends(require_roles("surveyor"))],
) -> ScopeResponse:
    return _scope(
        "surveyor",
        principal,
        ("surveyor",),
        "PR1-M5",
        "Assigned surveys, offline GPS capture and sync arrive in PR1-M5.",
    )


@router.get(
    "/officer/scope",
    response_model=ScopeResponse,
    summary="Officer area (land officer or district administrator)",
    responses={401: {"description": "Not authenticated."}, 403: {"description": "Wrong role."}},
)
async def officer_scope(
    principal: Annotated[Principal, Depends(require_roles("land_officer", "district_admin"))],
) -> ScopeResponse:
    return _scope(
        "officer",
        principal,
        ("land_officer", "district_admin"),
        "PR1-M6",
        (
            "Review queue, survey assignment, GIS map and approval arrive in PR1-M6. "
            "District scoping is applied from the local user record in PR1-M3; it is "
            "deliberately not taken from a token claim."
        ),
    )


@router.get(
    "/admin/scope",
    response_model=ScopeResponse,
    summary="Administration area (national administrator only)",
    responses={401: {"description": "Not authenticated."}, 403: {"description": "Wrong role."}},
)
async def admin_scope(
    principal: Annotated[Principal, Depends(require_roles("national_admin"))],
) -> ScopeResponse:
    return _scope(
        "admin",
        principal,
        ("national_admin",),
        "PR1-M6",
        "User, role and district management and the blockchain transaction view arrive later.",
    )
