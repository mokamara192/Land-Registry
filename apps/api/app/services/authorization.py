"""Permission catalogue: the six roles, their baselines and their ceilings (ADR-0018).

This is the code half of the PR2 authorization model:

    User -> Role -> Permissions -> Organization -> Jurisdiction -> Resource/Case

* The **role** comes from the verified Keycloak token (`realm_access.roles`).
* The **permissions** a role can ever carry are declared here: a *baseline* every
  holder receives and a *grantable* set that an administrator may add per
  membership. Baseline plus grantable is the role's *ceiling*; a grant outside the
  ceiling is refused when written and ignored when read.
* **Organization and jurisdiction** live in PostgreSQL (memberships and scopes) and
  are applied by `app.authz`. For the staff roles, the role alone grants nothing:
  permissions take effect only through an active membership and only inside its
  active scopes. Citizen permissions are relationship-scoped (own records) and
  surveyor field permissions are assignment-scoped (own assigned surveys).

Permission values keep the PR1 `resource:action` syntax, so PR1 code, tests and the
recorded `actor_capability` history stay valid. There is no `public` role: public
access is the absence of authentication.
"""

from __future__ import annotations

from enum import StrEnum


class Capability(StrEnum):
    """Permission codes. Named for the action, not the screen."""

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

    # Land officer / registrar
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

    # District / community officer
    DISTRICT_CASELOAD_MANAGE = "district:caseload_manage"
    CASE_ASSIGN = "case:assign"
    OFFICER_ACTIVITY_VIEW = "officer:activity_view"
    DISTRICT_MAP_VIEW = "district:map_view"
    DISTRICT_REPORT_VIEW = "district:report_view"
    AUDIT_VIEW_DISTRICT = "audit:view_district"

    # National / system administrator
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
    CERTIFICATE_VIEW = "certificate:view"
    #: Revocation is deliberately an administrator-only control, separate from issuance.
    CERTIFICATE_REVOKE = "certificate:revoke"

    # PR2-M1 identity and access administration
    #: See the staff directory (national: everyone; district: own district office).
    USER_VIEW = "user:view"
    #: Create and end memberships and their scopes (district: surveyor and land
    #: officer memberships of the own district office only).
    MEMBERSHIP_MANAGE = "membership:manage"
    #: Grant and revoke optional permissions within a role ceiling.
    GRANT_MANAGE = "grant:manage"
    ORGANIZATION_VIEW = "organization:view"

    # PR2-M1 legal / finance / compliance modular permissions (grant-only).
    AUDIT_READ = "audit:read"
    REPORT_READ = "report:read"
    COMPLIANCE_REVIEW = "compliance:review"
    INVESTIGATION_EXPORT = "investigation:export"
    DISPUTE_READ = "dispute:read"
    DISPUTE_MANAGE = "dispute:manage"
    RESTRICTION_MANAGE = "restriction:manage"
    OBJECTION_REVIEW = "objection:review"
    VALUATION_MANAGE = "valuation:manage"
    FEE_ASSESS = "fee:assess"
    PAYMENT_VERIFY = "payment:verify"
    RECEIPT_MANAGE = "receipt:manage"

    # PR2-M2 landholding groups and the rights register (matrix §3.4). Every one is
    # jurisdiction-scoped through the caller's memberships; none is held by citizens,
    # surveyors or the public.
    #: Read landholding groups, their members, representatives and consent evidence.
    GROUP_VIEW = "group:view"
    #: Register a group; add / end members; appoint / end representatives; record consent
    #: evidence.
    GROUP_MANAGE = "group:manage"
    #: Read the rights register of a parcel (non-restriction rights and their history).
    RIGHT_VIEW = "right:view"
    #: Register a new right (never OWNERSHIP, which mirrors PR1); set the parcel's
    #: landholding classification. Grant-only (registrar).
    RIGHT_REGISTER = "right:register"
    #: End a registered right (never a PR1-linked OWNERSHIP right). Grant-only.
    RIGHT_END = "right:end"
    #: Read restrictions on a parcel.
    RESTRICTION_VIEW = "restriction:view"
    #: Record a restriction (recorded only; not enforced until PR2-M5). Grant-only.
    RESTRICTION_APPLY = "restriction:apply"

    # PR2-M3 survey QA (matrix §3.3, ADR-0022 C-3). Surveyor grants, jurisdiction-scoped
    # through the surveyor membership. Never for the survey's assigned surveyor (SoD-2).
    #: Open and approve the technical QA of a submitted survey.
    SURVEY_QA_REVIEW = "survey:qa_review"
    #: Return a survey from QA for a corrected revision (reason required).
    SURVEY_QA_RETURN = "survey:qa_return"
    #: Mark an approved QA review as certified/attested.
    SURVEY_CERTIFY = "survey:certify"

    # PR2-M3 boundary-correction proposals (matrix §3.5 kind BOUNDARY, ADR-0022 C-2/C-3) and
    # controlled GIS export (matrix §3.3). There is deliberately no `correction:approve` or
    # `parcel:boundary_correct`: applying a correction needs PR2-M4 maker-checker and the
    # PR2-M10 BOUNDARY_VERSIONED ledger event, so no executing route exists.
    #: Create (and withdraw) a boundary-correction PROPOSAL from an accepted resurvey.
    CORRECTION_REQUEST = "correction:request"
    #: Review a boundary-correction proposal: start review, add notes, reject.
    CORRECTION_REVIEW = "correction:review"
    #: Controlled, audited GeoJSON export of a parcel workspace. Grant-only.
    GIS_EXPORT = "gis:export"


C = Capability

#: The six authenticated roles. Public access is the absence of a role, not a role.
ROLES: tuple[str, ...] = (
    "citizen",
    "surveyor",
    "land_officer",
    "district_admin",
    "legal_finance_compliance",
    "national_admin",
)

#: Roles whose permissions apply only through an active membership and its scopes.
SCOPED_ROLES: frozenset[str] = frozenset(
    {"land_officer", "district_admin", "legal_finance_compliance", "national_admin"}
)
#: Roles that may hold a membership (surveyor memberships record coverage for
#: survey assignment; surveyor field permissions stay assignment-scoped).
MEMBERSHIP_ROLES: frozenset[str] = SCOPED_ROLES | {"surveyor"}

_CITIZEN = frozenset(
    {
        C.APPLICATION_CREATE,
        C.APPLICATION_VIEW_OWN,
        C.APPLICATION_SUBMIT,
        C.DOCUMENT_UPLOAD_OWN,
        C.PARCEL_VIEW_OWN,
        C.CERTIFICATE_VIEW_OWN,
        C.TRANSFER_REQUEST,
        C.CERTIFICATE_VERIFY,
    }
)
_SURVEYOR = frozenset(
    {C.SURVEY_VIEW_ASSIGNED, C.SURVEY_CAPTURE, C.SURVEY_SYNC, C.SURVEY_SUBMIT, C.CERTIFICATE_VERIFY}
)
#: PR2-M3 QA grants (G·J). They apply only through an active surveyor membership and its
#: scopes; the field permissions above stay assignment-scoped.
_SURVEYOR_GRANTABLE = frozenset({C.SURVEY_QA_REVIEW, C.SURVEY_QA_RETURN, C.SURVEY_CERTIFY})
_LAND_OFFICER = frozenset(
    {
        C.APPLICATION_REVIEW,
        C.SURVEY_ASSIGN,
        C.SURVEY_REVIEW,
        C.APPLICATION_REJECT,
        C.CERTIFICATE_ISSUE,
        C.TRANSFER_REVIEW,
        C.CERTIFICATE_VERIFY,
        C.BLOCKCHAIN_STATUS_VIEW,
        C.BLOCKCHAIN_ANCHOR_REQUEST,
        C.BLOCKCHAIN_VERIFY,
        C.CERTIFICATE_VIEW,
        C.ORGANIZATION_VIEW,
        # PR2-M2
        C.GROUP_VIEW,
        C.GROUP_MANAGE,
        C.RIGHT_VIEW,
        C.RESTRICTION_VIEW,
        # PR2-M3 boundary-correction proposals (B·J; never applied in M3)
        C.CORRECTION_REQUEST,
        C.CORRECTION_REVIEW,
    }
)
#: Final approval powers are grants (matrix §3.2, §3.5): only some officers hold them.
_LAND_OFFICER_GRANTABLE = frozenset(
    {
        C.APPLICATION_APPROVE,
        C.PARCEL_REGISTER,
        C.OWNERSHIP_REGISTER,
        C.TRANSFER_APPROVE,
        C.DISTRICT_REPORT_VIEW,
        # PR2-M2 rights register (matrix §3.4; maker-checker arrives with PR2-M4)
        C.RIGHT_REGISTER,
        C.RIGHT_END,
        C.RESTRICTION_APPLY,
        # PR2-M3 controlled GIS export (G·J)
        C.GIS_EXPORT,
    }
)
_DISTRICT_ADMIN = frozenset(
    {
        C.DISTRICT_CASELOAD_MANAGE,
        C.CASE_ASSIGN,
        C.OFFICER_ACTIVITY_VIEW,
        C.DISTRICT_MAP_VIEW,
        C.DISTRICT_REPORT_VIEW,
        C.AUDIT_VIEW_DISTRICT,
        C.APPLICATION_REVIEW,
        C.SURVEY_ASSIGN,
        C.CERTIFICATE_VERIFY,
        C.BLOCKCHAIN_STATUS_VIEW,
        C.BLOCKCHAIN_VERIFY,
        C.CERTIFICATE_VIEW,
        C.USER_VIEW,
        C.MEMBERSHIP_MANAGE,
        C.ORGANIZATION_VIEW,
        # PR2-M2: district / community officers register and keep groups; read rights
        C.GROUP_VIEW,
        C.GROUP_MANAGE,
        C.RIGHT_VIEW,
        C.RESTRICTION_VIEW,
        # PR2-M3: request a boundary-correction proposal (B·J); review is the registry's
        C.CORRECTION_REQUEST,
    }
)
#: PR2-M3 controlled GIS export for district officers (G·J).
_DISTRICT_ADMIN_GRANTABLE = frozenset({C.GIS_EXPORT})
_LEGAL_FINANCE_COMPLIANCE = frozenset({C.CERTIFICATE_VERIFY, C.ORGANIZATION_VIEW})
_LEGAL_FINANCE_COMPLIANCE_GRANTABLE = frozenset(
    {
        C.AUDIT_READ,
        C.REPORT_READ,
        C.COMPLIANCE_REVIEW,
        C.INVESTIGATION_EXPORT,
        C.DISPUTE_READ,
        C.DISPUTE_MANAGE,
        C.RESTRICTION_MANAGE,
        C.OBJECTION_REVIEW,
        C.VALUATION_MANAGE,
        C.FEE_ASSESS,
        C.PAYMENT_VERIFY,
        C.RECEIPT_MANAGE,
        # PR2-M2 (read grants; restriction:manage above records and releases restrictions)
        C.GROUP_VIEW,
        C.RIGHT_VIEW,
        C.RESTRICTION_VIEW,
    }
)
_NATIONAL_ADMIN = frozenset(
    {
        C.USER_MANAGE,
        C.ROLE_MANAGE,
        C.DISTRICT_MANAGE,
        C.REFERENCE_DATA_MANAGE,
        C.RECORD_VIEW_NATIONAL,
        C.BLOCKCHAIN_TX_VIEW,
        C.AUDIT_VIEW_NATIONAL,
        C.REPORT_VIEW_NATIONAL,
        C.CERTIFICATE_VERIFY,
        C.BLOCKCHAIN_STATUS_VIEW,
        C.BLOCKCHAIN_ANCHOR_REQUEST,
        C.BLOCKCHAIN_VERIFY,
        C.CERTIFICATE_VIEW,
        C.CERTIFICATE_REVOKE,
        C.USER_VIEW,
        C.MEMBERSHIP_MANAGE,
        C.GRANT_MANAGE,
        C.ORGANIZATION_VIEW,
        # PR2-M2: national read of groups, rights and restrictions (never writes)
        C.GROUP_VIEW,
        C.RIGHT_VIEW,
        C.RESTRICTION_VIEW,
    }
)

#: What every holder of the role receives (staff: through an active membership).
ROLE_BASELINE: dict[str, frozenset[Capability]] = {
    "citizen": _CITIZEN,
    "surveyor": _SURVEYOR,
    "land_officer": _LAND_OFFICER,
    "district_admin": _DISTRICT_ADMIN,
    "legal_finance_compliance": _LEGAL_FINANCE_COMPLIANCE,
    "national_admin": _NATIONAL_ADMIN,
}
#: What an administrator may add per membership.
ROLE_GRANTABLE: dict[str, frozenset[Capability]] = {
    "citizen": frozenset(),
    "surveyor": _SURVEYOR_GRANTABLE,
    "land_officer": _LAND_OFFICER_GRANTABLE,
    "district_admin": _DISTRICT_ADMIN_GRANTABLE,
    "legal_finance_compliance": _LEGAL_FINANCE_COMPLIANCE_GRANTABLE,
    "national_admin": frozenset(),
}
#: Everything the role can ever carry.
ROLE_CEILING: dict[str, frozenset[Capability]] = {
    role: ROLE_BASELINE[role] | ROLE_GRANTABLE[role] for role in ROLES
}

#: The six application roles as a set.
APPLICATION_ROLES: frozenset[str] = frozenset(ROLES)

#: Order used to pick the primary role for navigation: broadest scope first.
PRIMARY_ROLE_ORDER: tuple[str, ...] = (
    "national_admin",
    "district_admin",
    "legal_finance_compliance",
    "land_officer",
    "surveyor",
    "citizen",
)


def parse_permission(value: str) -> Capability | None:
    """The catalogue entry for a permission string, or None if it is not one."""
    try:
        return Capability(value)
    except ValueError:
        return None


def is_grantable(role: str, permission: Capability) -> bool:
    """True when `permission` may be granted to a membership of `role`."""
    return permission in ROLE_GRANTABLE.get(role, frozenset())


def application_roles_of(roles: frozenset[str] | set[str] | list[str]) -> frozenset[str]:
    """Filter the caller's roles down to the ones this application defines."""
    return frozenset(role for role in roles if role in APPLICATION_ROLES)


def primary_role_of(roles: frozenset[str] | set[str] | list[str]) -> str | None:
    """The role a client should treat as primary for navigation.

    A user may legitimately hold more than one role. The order is from the broadest
    administrative scope down. Navigation only: it grants nothing.
    """
    for role in PRIMARY_ROLE_ORDER:
        if role in roles:
            return role
    return None
