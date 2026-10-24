"""Role-to-capability mapping.

This is the server's answer to "what may this user do?", and it is what the web
and mobile clients use to build their navigation. The clients never decide for
themselves: a capability list they were given is a presentation hint, and every
endpoint re-checks the role regardless.

Capability codes mirror the `permissions` catalogue that arrives with the
database in PR1-M3. Keeping the mapping in one module now means M3 replaces a
single lookup with a query, rather than hunting through route handlers.
"""

from __future__ import annotations

from enum import StrEnum


class Capability(StrEnum):
    """Fine-grained permission codes.

    Named for the action, not the screen, so the same capability can back a
    mobile screen and a web page without duplication.
    """

    # Citizen
    APPLICATION_CREATE = "application:create"
    APPLICATION_VIEW_OWN = "application:view_own"
    APPLICATION_SUBMIT = "application:submit"
    DOCUMENT_UPLOAD_OWN = "document:upload_own"
    PARCEL_VIEW_OWN = "parcel:view_own"
    CERTIFICATE_VIEW_OWN = "certificate:view_own"
    TRANSFER_REQUEST = "transfer:request"
    CERTIFICATE_VERIFY = "certificate:verify"

    # Surveyor
    SURVEY_VIEW_ASSIGNED = "survey:view_assigned"
    SURVEY_CAPTURE = "survey:capture"
    SURVEY_SYNC = "survey:sync"
    SURVEY_SUBMIT = "survey:submit"

    # Land officer
    APPLICATION_REVIEW = "application:review"
    SURVEY_ASSIGN = "survey:assign"
    SURVEY_REVIEW = "survey:review"
    APPLICATION_APPROVE = "application:approve"
    APPLICATION_REJECT = "application:reject"
    PARCEL_REGISTER = "parcel:register"
    OWNERSHIP_REGISTER = "ownership:register"
    CERTIFICATE_ISSUE = "certificate:issue"
    TRANSFER_REVIEW = "transfer:review"
    TRANSFER_APPROVE = "transfer:approve"

    # District administrator
    DISTRICT_CASELOAD_MANAGE = "district:caseload_manage"
    CASE_ASSIGN = "case:assign"
    OFFICER_ACTIVITY_VIEW = "officer:activity_view"
    DISTRICT_MAP_VIEW = "district:map_view"
    DISTRICT_REPORT_VIEW = "district:report_view"
    AUDIT_VIEW_DISTRICT = "audit:view_district"

    # National administrator
    USER_MANAGE = "user:manage"
    ROLE_MANAGE = "role:manage"
    DISTRICT_MANAGE = "district:manage"
    REFERENCE_DATA_MANAGE = "reference_data:manage"
    RECORD_VIEW_NATIONAL = "record:view_national"
    BLOCKCHAIN_TX_VIEW = "blockchain:tx_view"
    AUDIT_VIEW_NATIONAL = "audit:view_national"
    REPORT_VIEW_NATIONAL = "report:view_national"

    # PR1-M7 ledger anchoring (officer and administrator scope; never citizens)
    BLOCKCHAIN_STATUS_VIEW = "blockchain:status_view"
    BLOCKCHAIN_ANCHOR_REQUEST = "blockchain:anchor_request"
    BLOCKCHAIN_VERIFY = "blockchain:verify"

    # PR1-M8 prototype certificates (officer and administrator scope).
    # CERTIFICATE_ISSUE (land officer) and CERTIFICATE_VIEW_OWN (citizen) exist above.
    CERTIFICATE_VIEW = "certificate:view"
    #: Revocation is deliberately an administrator-only control, separate from issuance.
    CERTIFICATE_REVOKE = "certificate:revoke"


_CITIZEN: frozenset[Capability] = frozenset(
    {
        Capability.APPLICATION_CREATE,
        Capability.APPLICATION_VIEW_OWN,
        Capability.APPLICATION_SUBMIT,
        Capability.DOCUMENT_UPLOAD_OWN,
        Capability.PARCEL_VIEW_OWN,
        Capability.CERTIFICATE_VIEW_OWN,
        Capability.TRANSFER_REQUEST,
        Capability.CERTIFICATE_VERIFY,
    }
)

_SURVEYOR: frozenset[Capability] = frozenset(
    {
        Capability.SURVEY_VIEW_ASSIGNED,
        Capability.SURVEY_CAPTURE,
        Capability.SURVEY_SYNC,
        Capability.SURVEY_SUBMIT,
        Capability.CERTIFICATE_VERIFY,
    }
)

_LAND_OFFICER: frozenset[Capability] = frozenset(
    {
        Capability.APPLICATION_REVIEW,
        Capability.SURVEY_ASSIGN,
        Capability.SURVEY_REVIEW,
        Capability.APPLICATION_APPROVE,
        Capability.APPLICATION_REJECT,
        Capability.PARCEL_REGISTER,
        Capability.OWNERSHIP_REGISTER,
        Capability.CERTIFICATE_ISSUE,
        Capability.TRANSFER_REVIEW,
        Capability.TRANSFER_APPROVE,
        Capability.CERTIFICATE_VERIFY,
        Capability.BLOCKCHAIN_STATUS_VIEW,
        Capability.BLOCKCHAIN_ANCHOR_REQUEST,
        Capability.BLOCKCHAIN_VERIFY,
        Capability.CERTIFICATE_VIEW,
    }
)

_DISTRICT_ADMIN: frozenset[Capability] = frozenset(
    {
        Capability.DISTRICT_CASELOAD_MANAGE,
        Capability.CASE_ASSIGN,
        Capability.OFFICER_ACTIVITY_VIEW,
        Capability.DISTRICT_MAP_VIEW,
        Capability.DISTRICT_REPORT_VIEW,
        Capability.AUDIT_VIEW_DISTRICT,
        Capability.APPLICATION_REVIEW,
        Capability.SURVEY_ASSIGN,
        Capability.CERTIFICATE_VERIFY,
        Capability.BLOCKCHAIN_STATUS_VIEW,
        Capability.BLOCKCHAIN_VERIFY,
        Capability.CERTIFICATE_VIEW,
    }
)

_NATIONAL_ADMIN: frozenset[Capability] = frozenset(
    {
        Capability.USER_MANAGE,
        Capability.ROLE_MANAGE,
        Capability.DISTRICT_MANAGE,
        Capability.REFERENCE_DATA_MANAGE,
        Capability.RECORD_VIEW_NATIONAL,
        Capability.BLOCKCHAIN_TX_VIEW,
        Capability.AUDIT_VIEW_NATIONAL,
        Capability.REPORT_VIEW_NATIONAL,
        Capability.CERTIFICATE_VERIFY,
        Capability.BLOCKCHAIN_STATUS_VIEW,
        Capability.BLOCKCHAIN_ANCHOR_REQUEST,
        Capability.BLOCKCHAIN_VERIFY,
        Capability.CERTIFICATE_VIEW,
        Capability.CERTIFICATE_REVOKE,
    }
)

CAPABILITIES_BY_ROLE: dict[str, frozenset[Capability]] = {
    "citizen": _CITIZEN,
    "surveyor": _SURVEYOR,
    "land_officer": _LAND_OFFICER,
    "district_admin": _DISTRICT_ADMIN,
    "national_admin": _NATIONAL_ADMIN,
}

#: The five application roles. Public access is the absence of a role, not a role.
APPLICATION_ROLES: frozenset[str] = frozenset(CAPABILITIES_BY_ROLE)


def capabilities_for(roles: frozenset[str] | set[str] | list[str]) -> frozenset[Capability]:
    """Union of the capabilities granted by the caller's roles.

    A user with no application role gets an empty set: authentication on its own
    grants nothing. Unknown roles (for example Keycloak's built-in
    `offline_access`) contribute nothing rather than being an error.
    """
    granted: set[Capability] = set()
    for role in roles:
        granted |= CAPABILITIES_BY_ROLE.get(role, frozenset())
    return frozenset(granted)


def application_roles_of(roles: frozenset[str] | set[str] | list[str]) -> frozenset[str]:
    """Filter the caller's roles down to the ones this application defines."""
    return frozenset(role for role in roles if role in APPLICATION_ROLES)


def primary_role_of(roles: frozenset[str] | set[str] | list[str]) -> str | None:
    """The role a client should treat as primary for navigation.

    A user may legitimately hold more than one role. The order here is from the
    broadest administrative scope down, so a district administrator who is also
    an officer lands on the administrative experience and can switch.
    """
    for role in ("national_admin", "district_admin", "land_officer", "surveyor", "citizen"):
        if role in roles:
            return role
    return None
