"""PR2-M1 identity administration, audit read and registry summary contracts.

Request models forbid unknown fields. Responses carry only registry facts and synthetic
identities; no credential, token or Keycloak secret is ever part of a response.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ACCESS_NOTICE = (
    "PROTOTYPE — synthetic accounts, organizations and jurisdictions. Which real office may "
    "exercise which power: LEGAL VALIDATION REQUIRED."
)

AccountStatus = Literal["ACTIVE", "DISABLED"]
RoleName = Literal[
    "citizen",
    "surveyor",
    "land_officer",
    "district_admin",
    "legal_finance_compliance",
    "national_admin",
]
MembershipRole = Literal[
    "surveyor", "land_officer", "district_admin", "legal_finance_compliance", "national_admin"
]
ScopeLevel = Literal["NATIONAL", "DISTRICT", "ADMIN_AREA", "COMMUNITY"]
Reason = Field(min_length=3, max_length=500)


class _Request(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class _Response(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------
class AccountStatusRequest(_Request):
    status: AccountStatus
    reason: str = Reason
    expected_version: int = Field(alias="expectedVersion", ge=1)


class RoleChangeRequest(_Request):
    role: RoleName
    operation: Literal["ASSIGN", "REMOVE"]
    reason: str = Reason


class ScopeRequestModel(_Request):
    level: ScopeLevel
    district_id: UUID | None = Field(default=None, alias="districtId")
    administrative_area_id: UUID | None = Field(default=None, alias="administrativeAreaId")
    community_id: UUID | None = Field(default=None, alias="communityId")


class MembershipCreateRequest(_Request):
    organization_id: UUID = Field(alias="organizationId")
    role: MembershipRole
    scopes: list[ScopeRequestModel] = Field(min_length=1, max_length=20)
    reason: str = Reason


class ScopeCreateRequest(_Request):
    scope: ScopeRequestModel
    reason: str = Reason


class GrantCreateRequest(_Request):
    permission: str = Field(min_length=3, max_length=81, pattern=r"^[a-z_]{2,40}:[a-z_]{2,40}$")
    reason: str = Reason


class EndRequest(_Request):
    reason: str = Reason


class AccountRegisterRequest(_Request):
    username: str = Field(min_length=1, max_length=255)


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------
class OrganizationResponse(_Response):
    id: UUID
    code: str
    name: str
    organization_type: str = Field(alias="organizationType")
    district_code: str | None = Field(default=None, alias="districtCode")
    is_active: bool = Field(alias="isActive")


class OrganizationListResponse(_Response):
    items: list[OrganizationResponse]
    notice: str = ACCESS_NOTICE


class ReferenceGeographyResponse(_Response):
    districts: list[dict[str, Any]]
    areas: list[dict[str, Any]]
    communities: list[dict[str, Any]]


class DirectoryItemResponse(_Response):
    id: UUID
    username: str
    display_name: str | None = Field(default=None, alias="displayName")
    account_status: AccountStatus = Field(alias="accountStatus")
    last_seen_at: datetime | None = Field(default=None, alias="lastSeenAt")
    membership_roles: list[str] = Field(alias="membershipRoles")
    organizations: list[str]


class DirectoryResponse(_Response):
    items: list[DirectoryItemResponse]
    page: int
    page_size: int = Field(alias="pageSize")
    total: int
    notice: str = ACCESS_NOTICE


class ScopeResponseModel(_Response):
    id: UUID
    level: ScopeLevel
    district_code: str | None = Field(default=None, alias="districtCode")
    administrative_area_code: str | None = Field(default=None, alias="administrativeAreaCode")
    community_code: str | None = Field(default=None, alias="communityCode")
    status: str
    reason: str
    created_by_subject: str = Field(alias="createdBySubject")
    created_at: datetime = Field(alias="createdAt")
    revoked_at: datetime | None = Field(default=None, alias="revokedAt")
    revoke_reason: str | None = Field(default=None, alias="revokeReason")


class GrantResponse(_Response):
    id: UUID
    permission: str
    status: str
    reason: str
    granted_by_subject: str = Field(alias="grantedBySubject")
    granted_at: datetime = Field(alias="grantedAt")
    revoked_at: datetime | None = Field(default=None, alias="revokedAt")
    revoke_reason: str | None = Field(default=None, alias="revokeReason")
    #: False when the grant lies outside the role ceiling (stored but inert).
    effective: bool


class MembershipResponse(_Response):
    id: UUID
    organization_id: UUID = Field(alias="organizationId")
    organization_code: str = Field(alias="organizationCode")
    organization_name: str = Field(alias="organizationName")
    organization_type: str = Field(alias="organizationType")
    district_code: str | None = Field(default=None, alias="districtCode")
    role: str
    status: str
    reason: str
    created_by_subject: str = Field(alias="createdBySubject")
    created_at: datetime = Field(alias="createdAt")
    ended_at: datetime | None = Field(default=None, alias="endedAt")
    end_reason: str | None = Field(default=None, alias="endReason")
    scopes: list[ScopeResponseModel]
    grants: list[GrantResponse]
    baseline_permissions: list[str] = Field(alias="baselinePermissions")
    grantable_permissions: list[str] = Field(alias="grantablePermissions")


class AccountDetailResponse(_Response):
    id: UUID
    keycloak_subject: str = Field(alias="keycloakSubject")
    username: str
    display_name: str | None = Field(default=None, alias="displayName")
    account_status: AccountStatus = Field(alias="accountStatus")
    status_changed_at: datetime | None = Field(default=None, alias="statusChangedAt")
    status_reason: str | None = Field(default=None, alias="statusReason")
    first_seen_at: datetime | None = Field(default=None, alias="firstSeenAt")
    last_seen_at: datetime | None = Field(default=None, alias="lastSeenAt")
    version: int
    keycloak_available: bool = Field(alias="keycloakAvailable")
    keycloak_enabled: bool | None = Field(default=None, alias="keycloakEnabled")
    realm_roles: list[str] = Field(alias="realmRoles")
    memberships: list[MembershipResponse]
    allowed_actions: list[str] = Field(alias="allowedActions")
    notice: str = ACCESS_NOTICE


class RoleChangeResponse(_Response):
    realm_roles: list[str] = Field(alias="realmRoles")


class CreatedResponse(_Response):
    id: UUID


class MembershipSummaryResponse(_Response):
    """One active membership as seen by its own holder (`/me`)."""

    organization_code: str = Field(alias="organizationCode")
    organization_type: str = Field(alias="organizationType")
    role: str
    scopes: list[str]


class AuditEventSearchItem(_Response):
    id: UUID
    occurred_at: datetime = Field(alias="occurredAt")
    correlation_id: str | None = Field(default=None, alias="correlationId")
    actor_subject: str = Field(alias="actorSubject")
    actor_roles: list[str] = Field(alias="actorRoles")
    actor_permission: str | None = Field(default=None, alias="actorPermission")
    action: str
    outcome: str
    resource_type: str = Field(alias="resourceType")
    resource_id: UUID | None = Field(default=None, alias="resourceId")
    application_id: UUID | None = Field(default=None, alias="applicationId")
    district_code: str | None = Field(default=None, alias="districtCode")
    previous_state: dict[str, Any] | None = Field(default=None, alias="previousState")
    new_state: dict[str, Any] | None = Field(default=None, alias="newState")
    details: dict[str, Any]


class AuditEventSearchResponse(_Response):
    items: list[AuditEventSearchItem]
    page: int
    page_size: int = Field(alias="pageSize")
    total: int
    notice: str = (
        "PROTOTYPE — append-only audit trail of synthetic activity, filtered to your "
        "jurisdiction. Searching it is itself audited."
    )


class CountItem(_Response):
    district_code: str | None = Field(default=None, alias="districtCode")
    status: str
    count: int


class RegistrySummaryResponse(_Response):
    applications: list[CountItem]
    parcels: list[CountItem]
    transfers: list[CountItem]
    certificates: list[CountItem]
    notice: str = (
        "PROTOTYPE — counts of synthetic records in your jurisdiction. Not official "
        "statistics. LEGAL VALIDATION REQUIRED."
    )
