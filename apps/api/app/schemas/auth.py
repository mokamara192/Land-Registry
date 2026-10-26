"""Authentication and authorisation response contracts."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.identity import MembershipSummaryResponse


class PrincipalResponse(BaseModel):
    """Who the caller is, and what the server says they may do.

    Returned by `/api/v1/me`. Clients use `capabilities` and `primaryRole` to
    build navigation; the server re-checks the role on every request regardless,
    so a tampered client gains nothing.
    """

    model_config = ConfigDict(populate_by_name=True)

    subject: str = Field(description="Keycloak subject identifier (stable user ID).")
    username: str
    email: str | None = None
    full_name: str | None = Field(default=None, alias="fullName")
    roles: list[str] = Field(description="Application roles held by this user.")
    primary_role: str | None = Field(
        default=None,
        alias="primaryRole",
        description="Role a client should treat as primary for navigation.",
    )
    capabilities: list[str] = Field(
        description=(
            "Effective permission codes (PR2-M1): role baseline through active memberships "
            "and scopes, plus grants within the role ceiling. Presentation hints only."
        ),
    )
    client_id: str = Field(alias="clientId", description="OIDC client the token came from.")
    account_status: str = Field(
        default="ACTIVE",
        alias="accountStatus",
        description="Registry account status (PR2-M1). DISABLED holds no permission.",
    )
    memberships: list[MembershipSummaryResponse] = Field(
        default_factory=list,
        description="Active memberships with their jurisdiction scopes (PR2-M1).",
    )
    prototype: bool = True


class ScopeResponse(BaseModel):
    """What a given area permits this caller.

    These endpoints exist so each client can ask the server what it may do in an
    area instead of deciding locally. The business endpoints for each area arrive
    in PR1-M4 onwards beneath the same path prefix.
    """

    model_config = ConfigDict(populate_by_name=True)

    area: str
    granted: bool
    roles_permitted: list[str] = Field(alias="rolesPermitted")
    capabilities: list[str]
    available_from_milestone: str = Field(alias="availableFromMilestone")
    note: str


class AuthConfigResponse(BaseModel):
    """Public OIDC parameters a client needs to start a login.

    Safe to serve unauthenticated: it contains only values that must be public
    for OIDC to work. No client secret is ever included — the web client's
    secret stays on the Next.js server.
    """

    model_config = ConfigDict(populate_by_name=True)

    issuer: str
    authorization_endpoint: str = Field(alias="authorizationEndpoint")
    token_endpoint: str = Field(alias="tokenEndpoint")
    end_session_endpoint: str = Field(alias="endSessionEndpoint")
    realm: str
    mobile_client_id: str = Field(alias="mobileClientId")
    api_audience: str = Field(alias="apiAudience")
    scopes: list[str]
    pkce_required: bool = Field(alias="pkceRequired")
