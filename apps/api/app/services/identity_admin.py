"""User, role, membership, jurisdiction and grant administration (PR2-M1; closes PR1 S-12).

Rules (ADR-0018 and ADR-0019 acceptance clarifications):

* `user:view` - national scope sees every account; a district scope sees accounts with
  an active membership in an organization of that district. Others are refused
  (`outside_jurisdiction`); an account that does not exist is 404.
* `user:manage` (national) - enable or disable an account: the registry account and the
  Keycloak user together; disabling also ends the user's Keycloak sessions.
* `role:manage` (national) - assign or remove one of the six realm roles in Keycloak.
  Removing a staff role ends that role's memberships (and their scopes and grants).
* `membership:manage` - national: any membership. District scope: `surveyor` and
  `land_officer` memberships of the own district office only, with scopes inside it.
* `grant:manage` (national) - grant or revoke a permission within the role ceiling.
* Nobody administers their own account, roles, memberships, scopes or grants (SoD-4).
* Every change writes an audit row with the previous and new state; every refusal is
  audited as DENIED.

Keycloak is changed only here, server-side, through the service-account client. A
Keycloak call happens inside the database transaction, so a Keycloak failure rolls the
registry change back.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import DomainError
from app.core.logging import get_logger
from app.core.security import AuthorizationError, OutsideJurisdictionError, Principal
from app.integrations.keycloak_admin import KeycloakAdminClient, get_keycloak_admin
from app.repositories import identity as repo
from app.services import audit
from app.services.authorization import (
    APPLICATION_ROLES,
    MEMBERSHIP_ROLES,
    ROLE_BASELINE,
    Capability,
    is_grantable,
    parse_permission,
)

logger = get_logger(__name__)

#: Roles a district-scoped administrator may place in its own district office.
DISTRICT_MANAGEABLE_ROLES = frozenset({"surveyor", "land_officer"})
SCOPE_LEVELS = ("NATIONAL", "DISTRICT", "ADMIN_AREA", "COMMUNITY")


class AdminError(DomainError):
    """A refused administration request. The code is stable for clients."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        http_status: int = status.HTTP_422_UNPROCESSABLE_CONTENT,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.http_status = http_status
        super().__init__(message, details=details)


def _not_found(what: str) -> AdminError:
    return AdminError(
        f"{what}_not_found",
        f"The {what.replace('_', ' ')} was not found.",
        http_status=status.HTTP_404_NOT_FOUND,
    )


@dataclass(frozen=True, slots=True)
class ScopeRequest:
    level: str
    district_id: UUID | None = None
    administrative_area_id: UUID | None = None
    community_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class AccountDetail:
    account: repo.AccountRow
    memberships: list[repo.MembershipDetailRow]
    scopes: list[repo.ScopeDetailRow]
    grants: list[repo.GrantDetailRow]
    keycloak_available: bool
    keycloak_enabled: bool | None
    keycloak_roles: list[str]
    allowed_actions: list[str]


# ---------------------------------------------------------------------------
# Visibility and manageability
# ---------------------------------------------------------------------------
def _is_self(principal: Principal, account: repo.AccountRow) -> bool:
    return (
        principal.authz.user_account_id == account.id
        or principal.subject == account.keycloak_subject
    )


async def _can_view(session: AsyncSession, principal: Principal, account: repo.AccountRow) -> bool:
    scope = principal.authz.scope_for(Capability.USER_VIEW)
    if scope.national:
        return True
    if not scope.districts:
        return False
    return bool(await repo.account_districts(session, account.id) & scope.districts)


def _membership_manage_scope(principal: Principal):
    return principal.authz.scope_for(Capability.MEMBERSHIP_MANAGE)


def _may_manage_membership(
    principal: Principal, organization: repo.OrganizationRow, role: str
) -> bool:
    scope = _membership_manage_scope(principal)
    if scope.national:
        return True
    return (
        role in DISTRICT_MANAGEABLE_ROLES
        and organization.organization_type == "DISTRICT_LAND_OFFICE"
        and organization.district_id in scope.districts
    )


async def _refuse(
    session: AsyncSession,
    principal: Principal,
    error: DomainError,
    action: str,
    resource_type: str,
    resource_id: UUID | None,
    permission: Capability,
    district_id: UUID | None = None,
) -> None:
    await audit.record_outside(
        session,
        principal,
        action,
        audit.outcome_for(error),
        resource_type,
        resource_id,
        None,
        {"code": error.code},
        permission=permission.value,
        district_id=district_id,
    )
    raise error


def _self_refusal() -> AdminError:
    return AdminError(
        "self_administration_forbidden",
        "You cannot change your own account, roles, memberships, scopes or grants.",
        http_status=status.HTTP_403_FORBIDDEN,
    )


def _reason(value: str) -> str:
    text = (value or "").strip()
    if not 3 <= len(text) <= 500:
        raise AdminError("reason_required", "A reason of 3 to 500 characters is required.")
    return text


# ---------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------
async def directory(
    session: AsyncSession,
    principal: Principal,
    *,
    query: str | None,
    status_filter: str | None,
    role: str | None,
    page: int,
    page_size: int,
) -> tuple[list[repo.DirectoryRow], int]:
    scope = principal.authz.scope_for(Capability.USER_VIEW)
    async with session.begin():
        return await repo.directory(
            session,
            scope,
            query=query,
            status=status_filter,
            role=role,
            page=page,
            page_size=page_size,
        )


async def account_detail(
    session: AsyncSession, settings: Settings, principal: Principal, account_id: UUID
) -> AccountDetail:
    async with session.begin():
        account = await repo.get_account(session, account_id)
        if account is None:
            raise _not_found("user_account")
        visible = await _can_view(session, principal, account)
        memberships = await repo.list_memberships(session, account.id) if visible else []
        ids = [m.id for m in memberships]
        scopes = await repo.list_scopes(session, ids)
        grants = await repo.list_grants(session, ids)
    if not visible:
        await _refuse(
            session,
            principal,
            OutsideJurisdictionError("This record is outside your jurisdiction."),
            "USER_ACCOUNT_VIEW_REFUSED",
            "USER_ACCOUNT",
            account_id,
            Capability.USER_VIEW,
        )
    kc = get_keycloak_admin(settings)
    kc_available, kc_enabled, kc_roles = False, None, []
    if kc.configured:
        try:
            user = await kc.get_user(account.keycloak_subject)
            if user is not None:
                kc_enabled = user.enabled
                kc_roles = sorted(await kc.application_roles(account.keycloak_subject))
            kc_available = True
        except DomainError:
            kc_available = False
    return AccountDetail(
        account=account,
        memberships=memberships,
        scopes=scopes,
        grants=grants,
        keycloak_available=kc_available,
        keycloak_enabled=kc_enabled,
        keycloak_roles=kc_roles,
        allowed_actions=_allowed_actions(principal, account, memberships),
    )


def _allowed_actions(
    principal: Principal, account: repo.AccountRow, memberships: list[repo.MembershipDetailRow]
) -> list[str]:
    """Presentation hints only; every action is re-checked when it is posted."""
    if _is_self(principal, account) or principal.authz.disabled:
        return []
    ctx = principal.authz
    actions: list[str] = []
    if ctx.scope_for(Capability.USER_MANAGE).national:
        actions.append(
            "ENABLE_ACCOUNT" if account.account_status == "DISABLED" else "DISABLE_ACCOUNT"
        )
    if ctx.scope_for(Capability.ROLE_MANAGE).national:
        actions += ["ASSIGN_ROLE", "REMOVE_ROLE"]
    if ctx.has(Capability.MEMBERSHIP_MANAGE):
        actions += ["ADD_MEMBERSHIP", "END_MEMBERSHIP", "ADD_SCOPE", "REVOKE_SCOPE"]
    if ctx.scope_for(Capability.GRANT_MANAGE).national:
        actions += ["GRANT_PERMISSION", "REVOKE_GRANT"]
    return actions


async def list_organizations(session: AsyncSession) -> list[repo.OrganizationRow]:
    async with session.begin():
        return await repo.list_organizations(session)


async def reference_geography(session: AsyncSession) -> dict[str, list[dict[str, Any]]]:
    async with session.begin():
        return await repo.list_reference_geography(session)


# ---------------------------------------------------------------------------
# Account status (user:manage, national)
# ---------------------------------------------------------------------------
async def set_account_status(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    account_id: UUID,
    *,
    new_status: str,
    reason: str,
    expected_version: int,
) -> repo.AccountRow:
    action = "USER_ACCOUNT_DISABLED" if new_status == "DISABLED" else "USER_ACCOUNT_ENABLED"
    kc = get_keycloak_admin(settings)
    try:
        if new_status not in ("ACTIVE", "DISABLED"):
            raise AdminError("invalid_status", "Status must be ACTIVE or DISABLED.")
        note = _reason(reason)
        if not principal.authz.scope_for(Capability.USER_MANAGE).national:
            raise AuthorizationError("Your role does not permit this action.")
        async with session.begin():
            account = await repo.get_account(session, account_id, for_update=True)
            if account is None:
                raise _not_found("user_account")
            if _is_self(principal, account):
                raise _self_refusal()
            if account.version != expected_version:
                raise AdminError(
                    "version_conflict",
                    "The account changed. Reload and retry.",
                    http_status=status.HTTP_409_CONFLICT,
                    details={"currentVersion": account.version},
                )
            if account.account_status == new_status:
                raise AdminError(
                    "no_change",
                    f"The account is already {new_status}.",
                    http_status=status.HTTP_409_CONFLICT,
                )
            await repo.set_account_status(
                session,
                account.id,
                expected_version=expected_version,
                status=new_status,
                actor_subject=principal.subject,
                reason=note,
            )
            await _keycloak_enable(kc, account.keycloak_subject, new_status == "ACTIVE")
            await audit.record(
                session,
                principal,
                action,
                "SUCCESS",
                "USER_ACCOUNT",
                account.id,
                details={"username": account.username, "reason": note},
                permission=Capability.USER_MANAGE.value,
                previous_state={"accountStatus": account.account_status},
                new_state={"accountStatus": new_status},
            )
            updated = await repo.get_account(session, account.id)
    except DomainError as exc:
        await _refuse(
            session, principal, exc, action, "USER_ACCOUNT", account_id, Capability.USER_MANAGE
        )
        raise
    assert updated is not None
    return updated


async def _keycloak_enable(kc: KeycloakAdminClient, subject: str, enabled: bool) -> None:
    await kc.set_enabled(subject, enabled)
    if not enabled:
        await kc.logout(subject)


# ---------------------------------------------------------------------------
# Realm roles (role:manage, national)
# ---------------------------------------------------------------------------
async def change_role(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    account_id: UUID,
    *,
    role: str,
    operation: str,
    reason: str,
) -> list[str]:
    action = "USER_ROLE_ASSIGNED" if operation == "ASSIGN" else "USER_ROLE_REMOVED"
    kc = get_keycloak_admin(settings)
    try:
        if role not in APPLICATION_ROLES:
            raise AdminError("invalid_role", "Only the six application roles can be assigned.")
        if operation not in ("ASSIGN", "REMOVE"):
            raise AdminError("invalid_operation", "Operation must be ASSIGN or REMOVE.")
        note = _reason(reason)
        if not principal.authz.scope_for(Capability.ROLE_MANAGE).national:
            raise AuthorizationError("Your role does not permit this action.")
        async with session.begin():
            account = await repo.get_account(session, account_id, for_update=True)
            if account is None:
                raise _not_found("user_account")
            if _is_self(principal, account):
                raise _self_refusal()
            before = sorted(await kc.application_roles(account.keycloak_subject))
            ended: list[UUID] = []
            if operation == "ASSIGN":
                if role in before:
                    raise AdminError(
                        "no_change",
                        "The user already holds this role.",
                        http_status=status.HTTP_409_CONFLICT,
                    )
                await kc.assign_role(account.keycloak_subject, role)
            else:
                if role not in before:
                    raise AdminError(
                        "no_change",
                        "The user does not hold this role.",
                        http_status=status.HTTP_409_CONFLICT,
                    )
                ended = await repo.end_memberships_for_role(
                    session,
                    account.id,
                    role,
                    actor_subject=principal.subject,
                    reason=f"Role {role} removed: {note}"[:500],
                )
                await kc.remove_role(account.keycloak_subject, role)
            after = sorted(await kc.application_roles(account.keycloak_subject))
            await audit.record(
                session,
                principal,
                action,
                "SUCCESS",
                "USER_ACCOUNT",
                account.id,
                details={
                    "username": account.username,
                    "role": role,
                    "reason": note,
                    "endedMemberships": [str(m) for m in ended],
                },
                permission=Capability.ROLE_MANAGE.value,
                previous_state={"roles": before},
                new_state={"roles": after},
            )
    except DomainError as exc:
        await _refuse(
            session, principal, exc, action, "USER_ACCOUNT", account_id, Capability.ROLE_MANAGE
        )
        raise
    return after


async def register_account(
    session: AsyncSession, settings: Settings, principal: Principal, *, username: str
) -> repo.AccountRow:
    """Create the registry account of an existing Keycloak user (national user:manage)."""
    kc = get_keycloak_admin(settings)
    try:
        if not principal.authz.scope_for(Capability.USER_MANAGE).national:
            raise AuthorizationError("Your role does not permit this action.")
        user = await kc.find_user(username.strip())
        if user is None:
            raise _not_found("keycloak_user")
        async with session.begin():
            account_id, created = await repo.ensure_account(
                session, subject=user.id, username=user.username, display_name=user.display_name
            )
            if created:
                await audit.record(
                    session,
                    principal,
                    "USER_ACCOUNT_REGISTERED",
                    "SUCCESS",
                    "USER_ACCOUNT",
                    account_id,
                    details={"username": user.username},
                    permission=Capability.USER_MANAGE.value,
                    new_state={"accountStatus": "ACTIVE"},
                )
            account = await repo.get_account(session, account_id)
    except DomainError as exc:
        await _refuse(
            session,
            principal,
            exc,
            "USER_ACCOUNT_REGISTERED",
            "USER_ACCOUNT",
            None,
            Capability.USER_MANAGE,
        )
        raise
    assert account is not None
    return account


# ---------------------------------------------------------------------------
# Memberships and scopes (membership:manage)
# ---------------------------------------------------------------------------
async def _validate_scope(
    session: AsyncSession, organization: repo.OrganizationRow, request: ScopeRequest
) -> ScopeRequest:
    """Normalise and check one scope against the organization. Raises AdminError."""
    level = request.level
    if level not in SCOPE_LEVELS:
        raise AdminError("invalid_scope", "Unknown scope level.")
    district = request.district_id
    if level == "NATIONAL":
        if district or request.administrative_area_id or request.community_id:
            raise AdminError("invalid_scope", "A national scope names no place.")
        if organization.organization_type != "NATIONAL_REGISTRY":
            raise AdminError(
                "invalid_scope", "Only a national registry membership can hold national scope."
            )
        return ScopeRequest(level="NATIONAL")
    if level == "ADMIN_AREA":
        if request.administrative_area_id is None or request.community_id is not None:
            raise AdminError("invalid_scope", "An area scope names exactly one area.")
        district = await repo.area_district(session, request.administrative_area_id)
    elif level == "COMMUNITY":
        if request.community_id is None or request.administrative_area_id is not None:
            raise AdminError("invalid_scope", "A community scope names exactly one community.")
        district = await repo.community_district(session, request.community_id)
    elif request.administrative_area_id or request.community_id:
        raise AdminError("invalid_scope", "A district scope names only a district.")
    if district is None or not await repo.district_exists(session, district):
        raise AdminError("invalid_scope", "The scope's place does not exist.")
    if request.district_id is not None and request.district_id != district:
        raise AdminError("invalid_scope", "The area or community is not in that district.")
    if (
        organization.organization_type == "DISTRICT_LAND_OFFICE"
        and organization.district_id != district
    ):
        raise AdminError(
            "scope_outside_organization",
            "A district office can only hold jurisdiction inside its district.",
        )
    return ScopeRequest(
        level=level,
        district_id=district,
        administrative_area_id=request.administrative_area_id,
        community_id=request.community_id,
    )


def _district_admin_may_place(principal: Principal, scope_request: ScopeRequest) -> bool:
    scope = _membership_manage_scope(principal)
    return scope.national or (
        scope_request.level != "NATIONAL" and scope_request.district_id in scope.districts
    )


def _role_fits(role: str, organization_type: str) -> bool:
    return (
        (role == "national_admin" and organization_type == "NATIONAL_REGISTRY")
        or (
            role in ("district_admin", "land_officer", "surveyor")
            and organization_type == "DISTRICT_LAND_OFFICE"
        )
        or (
            role == "legal_finance_compliance"
            and organization_type in ("NATIONAL_REGISTRY", "DISTRICT_LAND_OFFICE")
        )
    )


def _scope_state(s: ScopeRequest) -> dict[str, Any]:
    return {
        "level": s.level,
        "districtId": str(s.district_id) if s.district_id else None,
        "administrativeAreaId": str(s.administrative_area_id) if s.administrative_area_id else None,
        "communityId": str(s.community_id) if s.community_id else None,
    }


async def add_membership(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    account_id: UUID,
    *,
    organization_id: UUID,
    role: str,
    scopes: list[ScopeRequest],
    reason: str,
) -> UUID:
    kc = get_keycloak_admin(settings)
    district_for_audit: UUID | None = None
    try:
        note = _reason(reason)
        if role not in MEMBERSHIP_ROLES:
            raise AdminError("invalid_role", "This role does not take a membership.")
        if not scopes:
            raise AdminError("scope_required", "A membership needs at least one scope.")
        if not principal.authz.has(Capability.MEMBERSHIP_MANAGE):
            raise AuthorizationError("Your role does not permit this action.")
        async with session.begin():
            account = await repo.get_account(session, account_id, for_update=True)
            if account is None:
                raise _not_found("user_account")
            if _is_self(principal, account):
                raise _self_refusal()
            organization = await repo.get_organization(session, organization_id)
            if organization is None or not organization.is_active:
                raise _not_found("organization")
            district_for_audit = organization.district_id
            if not _role_fits(role, organization.organization_type):
                raise AdminError(
                    "organization_role_mismatch",
                    f"Role {role} cannot be held in this organization type.",
                )
            if not _may_manage_membership(principal, organization, role):
                raise OutsideJurisdictionError("This record is outside your jurisdiction.")
            checked = [await _validate_scope(session, organization, s) for s in scopes]
            if not all(_district_admin_may_place(principal, s) for s in checked):
                raise OutsideJurisdictionError("This record is outside your jurisdiction.")
            if await repo.find_active_membership(session, account.id, organization.id, role):
                raise AdminError(
                    "membership_exists",
                    "The user already holds this role in this organization.",
                    http_status=status.HTTP_409_CONFLICT,
                )
            held = await kc.application_roles(account.keycloak_subject)
            if role not in held:
                raise AdminError(
                    "role_not_held",
                    "Assign the realm role in Keycloak before adding the membership.",
                )
            membership_id = await repo.insert_membership(
                session,
                account_id=account.id,
                organization_id=organization.id,
                role=role,
                reason=note,
                actor_subject=principal.subject,
            )
            for s in checked:
                if await repo.find_active_scope(
                    session,
                    membership_id,
                    s.level,
                    s.district_id,
                    s.administrative_area_id,
                    s.community_id,
                ):
                    continue
                await repo.insert_scope(
                    session,
                    membership_id=membership_id,
                    level=s.level,
                    district_id=s.district_id,
                    area_id=s.administrative_area_id,
                    community_id=s.community_id,
                    reason=note,
                    actor_subject=principal.subject,
                )
            await audit.record(
                session,
                principal,
                "USER_MEMBERSHIP_CREATED",
                "SUCCESS",
                "USER_MEMBERSHIP",
                membership_id,
                details={
                    "username": account.username,
                    "organization": organization.code,
                    "role": role,
                    "reason": note,
                },
                permission=Capability.MEMBERSHIP_MANAGE.value,
                organization_id=None,
                district_id=organization.district_id,
                new_state={
                    "role": role,
                    "organization": organization.code,
                    "scopes": [_scope_state(s) for s in checked],
                },
            )
    except DomainError as exc:
        await _refuse(
            session,
            principal,
            exc,
            "USER_MEMBERSHIP_CREATED",
            "USER_ACCOUNT",
            account_id,
            Capability.MEMBERSHIP_MANAGE,
            district_for_audit,
        )
        raise
    return membership_id


async def end_membership(
    session: AsyncSession, principal: Principal, membership_id: UUID, *, reason: str
) -> None:
    district_for_audit: UUID | None = None
    try:
        note = _reason(reason)
        if not principal.authz.has(Capability.MEMBERSHIP_MANAGE):
            raise AuthorizationError("Your role does not permit this action.")
        async with session.begin():
            membership = await repo.get_membership(session, membership_id, for_update=True)
            if membership is None:
                raise _not_found("membership")
            district_for_audit = membership.organization_district_id
            account = await repo.get_account(session, membership.user_account_id)
            assert account is not None
            if _is_self(principal, account):
                raise _self_refusal()
            organization = await repo.get_organization(session, membership.organization_id)
            assert organization is not None
            if not _may_manage_membership(principal, organization, membership.role):
                raise OutsideJurisdictionError("This record is outside your jurisdiction.")
            if membership.status != "ACTIVE":
                raise AdminError(
                    "already_ended",
                    "The membership has already ended.",
                    http_status=status.HTTP_409_CONFLICT,
                )
            await repo.end_membership(
                session, membership.id, actor_subject=principal.subject, reason=note
            )
            await audit.record(
                session,
                principal,
                "USER_MEMBERSHIP_ENDED",
                "SUCCESS",
                "USER_MEMBERSHIP",
                membership.id,
                details={
                    "username": account.username,
                    "organization": membership.organization_code,
                    "role": membership.role,
                    "reason": note,
                },
                permission=Capability.MEMBERSHIP_MANAGE.value,
                district_id=membership.organization_district_id,
                previous_state={"status": "ACTIVE"},
                new_state={"status": "ENDED"},
            )
    except DomainError as exc:
        await _refuse(
            session,
            principal,
            exc,
            "USER_MEMBERSHIP_ENDED",
            "USER_MEMBERSHIP",
            membership_id,
            Capability.MEMBERSHIP_MANAGE,
            district_for_audit,
        )
        raise


async def add_scope(
    session: AsyncSession,
    principal: Principal,
    membership_id: UUID,
    *,
    scope: ScopeRequest,
    reason: str,
) -> UUID:
    district_for_audit: UUID | None = None
    try:
        note = _reason(reason)
        if not principal.authz.has(Capability.MEMBERSHIP_MANAGE):
            raise AuthorizationError("Your role does not permit this action.")
        async with session.begin():
            membership = await repo.get_membership(session, membership_id, for_update=True)
            if membership is None:
                raise _not_found("membership")
            district_for_audit = membership.organization_district_id
            account = await repo.get_account(session, membership.user_account_id)
            assert account is not None
            if _is_self(principal, account):
                raise _self_refusal()
            organization = await repo.get_organization(session, membership.organization_id)
            assert organization is not None
            if not _may_manage_membership(principal, organization, membership.role):
                raise OutsideJurisdictionError("This record is outside your jurisdiction.")
            if membership.status != "ACTIVE":
                raise AdminError(
                    "membership_ended",
                    "The membership has ended.",
                    http_status=status.HTTP_409_CONFLICT,
                )
            checked = await _validate_scope(session, organization, scope)
            if not _district_admin_may_place(principal, checked):
                raise OutsideJurisdictionError("This record is outside your jurisdiction.")
            if await repo.find_active_scope(
                session,
                membership.id,
                checked.level,
                checked.district_id,
                checked.administrative_area_id,
                checked.community_id,
            ):
                raise AdminError(
                    "scope_exists",
                    "The membership already holds this scope.",
                    http_status=status.HTTP_409_CONFLICT,
                )
            scope_id = await repo.insert_scope(
                session,
                membership_id=membership.id,
                level=checked.level,
                district_id=checked.district_id,
                area_id=checked.administrative_area_id,
                community_id=checked.community_id,
                reason=note,
                actor_subject=principal.subject,
            )
            await audit.record(
                session,
                principal,
                "MEMBERSHIP_SCOPE_ADDED",
                "SUCCESS",
                "MEMBERSHIP_SCOPE",
                scope_id,
                details={
                    "username": account.username,
                    "membershipId": str(membership.id),
                    "reason": note,
                },
                permission=Capability.MEMBERSHIP_MANAGE.value,
                district_id=checked.district_id,
                new_state=_scope_state(checked),
            )
    except DomainError as exc:
        await _refuse(
            session,
            principal,
            exc,
            "MEMBERSHIP_SCOPE_ADDED",
            "USER_MEMBERSHIP",
            membership_id,
            Capability.MEMBERSHIP_MANAGE,
            district_for_audit,
        )
        raise
    return scope_id


async def revoke_scope(
    session: AsyncSession, principal: Principal, scope_id: UUID, *, reason: str
) -> None:
    district_for_audit: UUID | None = None
    try:
        note = _reason(reason)
        if not principal.authz.has(Capability.MEMBERSHIP_MANAGE):
            raise AuthorizationError("Your role does not permit this action.")
        async with session.begin():
            scope = await repo.get_scope(session, scope_id, for_update=True)
            if scope is None:
                raise _not_found("scope")
            district_for_audit = scope.district_id
            membership = await repo.get_membership(session, scope.membership_id)
            assert membership is not None
            account = await repo.get_account(session, membership.user_account_id)
            assert account is not None
            if _is_self(principal, account):
                raise _self_refusal()
            organization = await repo.get_organization(session, membership.organization_id)
            assert organization is not None
            if not _may_manage_membership(principal, organization, membership.role):
                raise OutsideJurisdictionError("This record is outside your jurisdiction.")
            if scope.status != "ACTIVE":
                raise AdminError(
                    "already_revoked",
                    "The scope has already been revoked.",
                    http_status=status.HTTP_409_CONFLICT,
                )
            await repo.revoke_scope(session, scope.id, actor_subject=principal.subject, reason=note)
            await audit.record(
                session,
                principal,
                "MEMBERSHIP_SCOPE_REVOKED",
                "SUCCESS",
                "MEMBERSHIP_SCOPE",
                scope.id,
                details={
                    "username": account.username,
                    "membershipId": str(membership.id),
                    "reason": note,
                },
                permission=Capability.MEMBERSHIP_MANAGE.value,
                district_id=scope.district_id,
                previous_state={"status": "ACTIVE", "level": scope.scope_level},
                new_state={"status": "REVOKED"},
            )
    except DomainError as exc:
        await _refuse(
            session,
            principal,
            exc,
            "MEMBERSHIP_SCOPE_REVOKED",
            "MEMBERSHIP_SCOPE",
            scope_id,
            Capability.MEMBERSHIP_MANAGE,
            district_for_audit,
        )
        raise


# ---------------------------------------------------------------------------
# Grants (grant:manage, national)
# ---------------------------------------------------------------------------
async def grant_permission(
    session: AsyncSession,
    principal: Principal,
    membership_id: UUID,
    *,
    permission: str,
    reason: str,
) -> UUID:
    try:
        note = _reason(reason)
        if not principal.authz.scope_for(Capability.GRANT_MANAGE).national:
            raise AuthorizationError("Your role does not permit this action.")
        parsed = parse_permission(permission)
        async with session.begin():
            membership = await repo.get_membership(session, membership_id, for_update=True)
            if membership is None:
                raise _not_found("membership")
            account = await repo.get_account(session, membership.user_account_id)
            assert account is not None
            if _is_self(principal, account):
                raise _self_refusal()
            if membership.status != "ACTIVE":
                raise AdminError(
                    "membership_ended",
                    "The membership has ended.",
                    http_status=status.HTTP_409_CONFLICT,
                )
            if parsed is None or not is_grantable(membership.role, parsed):
                raise AdminError(
                    "permission_not_grantable",
                    "This permission is outside the role's ceiling and cannot be granted.",
                    details={
                        "role": membership.role,
                        "baseline": parsed is not None
                        and parsed in ROLE_BASELINE.get(membership.role, frozenset()),
                    },
                )
            if await repo.find_active_grant(session, membership.id, parsed.value):
                raise AdminError(
                    "grant_exists",
                    "The membership already holds this grant.",
                    http_status=status.HTTP_409_CONFLICT,
                )
            grant_id = await repo.insert_grant(
                session,
                membership_id=membership.id,
                permission=parsed.value,
                reason=note,
                actor_subject=principal.subject,
            )
            await audit.record(
                session,
                principal,
                "PERMISSION_GRANTED",
                "SUCCESS",
                "PERMISSION_GRANT",
                grant_id,
                details={
                    "username": account.username,
                    "membershipId": str(membership.id),
                    "role": membership.role,
                    "reason": note,
                },
                permission=Capability.GRANT_MANAGE.value,
                district_id=membership.organization_district_id,
                new_state={"permission": parsed.value, "status": "ACTIVE"},
            )
    except DomainError as exc:
        await _refuse(
            session,
            principal,
            exc,
            "PERMISSION_GRANTED",
            "USER_MEMBERSHIP",
            membership_id,
            Capability.GRANT_MANAGE,
        )
        raise
    return grant_id


async def revoke_grant(
    session: AsyncSession, principal: Principal, grant_id: UUID, *, reason: str
) -> None:
    try:
        note = _reason(reason)
        if not principal.authz.scope_for(Capability.GRANT_MANAGE).national:
            raise AuthorizationError("Your role does not permit this action.")
        async with session.begin():
            grant = await repo.get_grant(session, grant_id, for_update=True)
            if grant is None:
                raise _not_found("grant")
            membership = await repo.get_membership(session, grant.membership_id)
            assert membership is not None
            account = await repo.get_account(session, membership.user_account_id)
            assert account is not None
            if _is_self(principal, account):
                raise _self_refusal()
            if grant.status != "ACTIVE":
                raise AdminError(
                    "already_revoked",
                    "The grant has already been revoked.",
                    http_status=status.HTTP_409_CONFLICT,
                )
            await repo.revoke_grant(session, grant.id, actor_subject=principal.subject, reason=note)
            await audit.record(
                session,
                principal,
                "PERMISSION_REVOKED",
                "SUCCESS",
                "PERMISSION_GRANT",
                grant.id,
                details={
                    "username": account.username,
                    "membershipId": str(membership.id),
                    "reason": note,
                },
                permission=Capability.GRANT_MANAGE.value,
                district_id=membership.organization_district_id,
                previous_state={"permission": grant.permission, "status": "ACTIVE"},
                new_state={"permission": grant.permission, "status": "REVOKED"},
            )
    except DomainError as exc:
        await _refuse(
            session,
            principal,
            exc,
            "PERMISSION_REVOKED",
            "PERMISSION_GRANT",
            grant_id,
            Capability.GRANT_MANAGE,
        )
        raise
