"""PR2-M2 landholding groups and the land-rights register (ADR-0020, ADR-0021 Option A).

Authorization (ADR-0018 / ADR-0019, PR2-M1 model): every route is guarded by a permission
whose jurisdiction is resolved from the addressed record (`app.authz.guards`); every list
and search filters IN SQL by the caller's scope; body-addressed records (a group named as
a holder, a district for a new group) are checked again here with `covers()`. Missing,
inactive or malformed scope fails closed because it yields an empty `ScopeSet`.

Rules this service adds on top of the database (which enforces shape, history and the
PR1 link by itself):

* `OWNERSHIP` is never registered here: it mirrors PR1 `ownership_interests` and is opened
  and ended only by the database with the PR1 interest.
* A restriction is recorded only. Nothing here or anywhere in PR2-M2 blocks a transaction
  because of it; enforcement is PR2-M5 (ADR-0024).
* Consent records are evidence only. Nothing counts them or decides sufficiency.
* Every change is audited in the same transaction with its previous / new state; every
  refusal is audited after rollback with its outcome (DENIED, CONFLICT, ...).

PROTOTYPE, synthetic data. Legal meaning of every group, right and restriction:
LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import Jurisdiction
from app.core.errors import DomainError
from app.core.security import AuthorizationError, OutsideJurisdictionError, Principal
from app.db.errors import pg_attribute, translate_db_error
from app.repositories import land_rights as repo
from app.services import audit
from app.services.authorization import Capability

REGISTER_NOTICE = (
    "PROTOTYPE rights register on synthetic data. Not a legally binding land title. The "
    "legal effect of every right and the priority between rights: LEGAL VALIDATION REQUIRED."
)
RESTRICTION_NOTICE = (
    "RECORDED ONLY. PR2-M2 does not enforce restrictions: a recorded restriction does not "
    "block a transfer or any other transaction. Enforcement arrives with PR2-M5. Legal "
    "force of a restriction: LEGAL VALIDATION REQUIRED."
)
GROUP_NOTICE = (
    "PROTOTYPE synthetic landholding group. The legal definition of family and community "
    "land, the effect of membership, representative authority, succession and inheritance: "
    "LEGAL VALIDATION REQUIRED."
)
CONSENT_NOTICE = (
    "Evidence only. The system does not count consent, apply a threshold or quorum, or "
    "decide whether consent is sufficient. LEGAL VALIDATION REQUIRED."
)

#: Database rules with a stable client code.
_CONSTRAINT_CODES: dict[str, tuple[str, int, str]] = {
    "land_rights_ownership_share_total": (
        "ownership_share_exceeded",
        status.HTTP_409_CONFLICT,
        "The parcel's current ownership shares would exceed the whole.",
    ),
    "landholding_group_members_one_active": (
        "member_already_active",
        status.HTTP_409_CONFLICT,
        "This person is already an active member of the group.",
    ),
    "landholding_group_representatives_one_primary": (
        "primary_representative_exists",
        status.HTTP_409_CONFLICT,
        "The group already has an active PRIMARY representative; end or replace it first.",
    ),
    "landholding_group_representatives_one_active": (
        "representative_already_active",
        status.HTTP_409_CONFLICT,
        "This person is already an active representative of the group.",
    ),
    "land_rights_holder_rule": (
        "holder_not_allowed",
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "This holder type is not allowed for the right type.",
    ),
    "land_rights_share_rule": (
        "share_rule",
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "The right type requires a share, or takes none.",
    ),
}


class RegistryError(DomainError):
    """A refused register request. The code is stable for clients."""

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


def _not_found(what: str) -> RegistryError:
    return RegistryError(
        f"{what}_not_found",
        f"The {what.replace('_', ' ')} was not found.",
        http_status=status.HTTP_404_NOT_FOUND,
    )


def _conflict(code: str, message: str) -> RegistryError:
    return RegistryError(code, message, http_status=status.HTTP_409_CONFLICT)


def _outside() -> OutsideJurisdictionError:
    return OutsideJurisdictionError("This record is outside your jurisdiction.")


def _db_error(exc: DBAPIError) -> DomainError:
    rule = pg_attribute(exc, "constraint_name") or ""
    if rule in _CONSTRAINT_CODES:
        code, http, message = _CONSTRAINT_CODES[rule]
        return RegistryError(code, message, http_status=http, details={"rule": rule})
    translated = translate_db_error(exc)
    if translated is not None:
        return translated
    raise exc


def _today() -> date:
    return datetime.now(UTC).date()


def _text(value: str | None, *, low: int, high: int, field_name: str) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if not low <= len(cleaned) <= high:
        raise RegistryError(
            "invalid_text",
            f"{field_name} must be {low} to {high} characters.",
            details={"field": field_name},
        )
    return cleaned


def _reason(value: str) -> str:
    cleaned = _text(value, low=3, high=500, field_name="reason")
    if cleaned is None:
        raise RegistryError("reason_required", "A reason of 3 to 500 characters is required.")
    return cleaned


def _past_or_today(value: date, field_name: str) -> date:
    if value > _today():
        raise RegistryError(
            "date_in_future",
            f"{field_name} cannot be in the future.",
            details={"field": field_name},
        )
    return value


def _not_before(value: date, start: date, field_name: str) -> date:
    if value < start:
        raise RegistryError(
            "end_before_start",
            f"{field_name} cannot be before the start date.",
            details={"field": field_name},
        )
    return value


async def _refuse(
    session: AsyncSession,
    principal: Principal,
    error: DomainError,
    action: str,
    resource_type: str,
    resource_id: UUID | None,
    permission: Capability,
    district_id: UUID | None,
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


def _where_group(g: repo.GroupRow) -> Jurisdiction:
    return Jurisdiction(g.district_id, g.community_id, g.administrative_area_id)


def _where_parcel(p: repo.ParcelRow) -> Jurisdiction:
    return Jurisdiction(p.district_id, p.community_id, p.administrative_area_id)


def _where_right(r: repo.RightRow) -> Jurisdiction:
    return Jurisdiction(r.district_id, r.community_id, r.administrative_area_id)


def _require(principal: Principal, permission: Capability, where: Jurisdiction) -> None:
    """Defence in depth: the guard has already checked; a body-addressed record is new here."""
    if principal.authz.disabled or not principal.authz.has(permission):
        raise AuthorizationError("Your role does not permit this action.")
    if not principal.authz.covers(permission, where):
        raise _outside()


def _org(principal: Principal, permission: Capability, where: Jurisdiction) -> UUID | None:
    return principal.authz.organization_for(permission, where)


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Reference:
    classifications: list[repo.ClassificationRow]
    right_types: list[repo.RightTypeRow]


async def reference(session: AsyncSession) -> Reference:
    async with session.begin():
        return Reference(
            await repo.list_classifications(session), await repo.list_right_types(session)
        )


# ---------------------------------------------------------------------------
# Groups: reads
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class HistoryEntry:
    at: datetime
    effective_on: date | None
    kind: str
    subject: str
    actor: str
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class GroupDetail:
    group: repo.GroupRow
    members: list[repo.PartyRow]
    representatives: list[repo.PartyRow]
    consents: list[repo.ConsentRow]
    #: Rights held by the group on parcels inside the caller's `right:view` scope; None when
    #: the caller holds no `right:view` at all.
    held_rights: list[repo.RightRow] | None
    history: list[HistoryEntry] = field(default_factory=list)


async def list_groups(
    session: AsyncSession,
    principal: Principal,
    *,
    query: str | None,
    status_filter: str | None,
    classification: str | None,
    page: int,
    page_size: int,
) -> tuple[list[repo.GroupRow], int]:
    scope = principal.authz.scope_for(Capability.GROUP_VIEW)
    async with session.begin():
        return await repo.list_groups(
            session,
            scope,
            query=query,
            status=status_filter,
            classification=classification,
            page=page,
            page_size=page_size,
        )


def _history(detail: GroupDetail) -> list[HistoryEntry]:
    g = detail.group
    entries = [HistoryEntry(g.created_at, None, "GROUP_CREATED", g.group_ref, g.created_by_subject)]
    for kind, rows in (("MEMBER", detail.members), ("REPRESENTATIVE", detail.representatives)):
        for r in rows:
            subject = f"{r.display_name} ({r.category})"
            added = "MEMBER_ADDED" if kind == "MEMBER" else "REPRESENTATIVE_APPOINTED"
            entries.append(
                HistoryEntry(r.created_at, r.start_date, added, subject, r.created_by_subject)
            )
            if r.ended_at is not None:
                entries.append(
                    HistoryEntry(
                        r.ended_at,
                        r.end_date,
                        f"{kind}_ENDED",
                        subject,
                        r.ended_by_subject or "",
                        r.end_reason,
                    )
                )
    for c in detail.consents:
        entries.append(
            HistoryEntry(
                c.recorded_at,
                c.responded_on,
                "CONSENT_EVIDENCE_RECORDED",
                f"{c.respondent_name}: {c.response}",
                c.recorded_by_subject,
            )
        )
    return sorted(entries, key=lambda e: e.at)


async def group_detail(session: AsyncSession, principal: Principal, group_id: UUID) -> GroupDetail:
    async with session.begin():
        g = await repo.get_group(session, group_id)
        if g is None:
            raise _not_found("landholding_group")
        if not principal.authz.covers(Capability.GROUP_VIEW, _where_group(g)):
            raise _outside()
        held = None
        if principal.authz.has(Capability.RIGHT_VIEW):
            held = await repo.group_rights(
                session, g.id, principal.authz.scope_for(Capability.RIGHT_VIEW)
            )
        detail = GroupDetail(
            group=g,
            members=await repo.list_parties(session, "member", g.id),
            representatives=await repo.list_parties(session, "representative", g.id),
            consents=await repo.list_consents(session, g.id),
            held_rights=held,
        )
    return GroupDetail(
        group=detail.group,
        members=detail.members,
        representatives=detail.representatives,
        consents=detail.consents,
        held_rights=detail.held_rights,
        history=_history(detail),
    )


async def search_persons(
    session: AsyncSession, principal: Principal, *, query: str, limit: int
) -> list[repo.PersonOption]:
    scope = principal.authz.scope_for(Capability.GROUP_MANAGE, Capability.RIGHT_REGISTER)
    async with session.begin():
        return await repo.search_persons(session, scope, query=query, limit=limit)


# ---------------------------------------------------------------------------
# Groups: writes (group:manage)
# ---------------------------------------------------------------------------
async def create_group(
    session: AsyncSession,
    principal: Principal,
    *,
    name: str,
    classification_code: str,
    district_id: UUID,
    community_id: UUID | None,
    evidence_reference: str | None,
    evidence_note: str | None,
) -> UUID:
    permission = Capability.GROUP_MANAGE
    where: Jurisdiction | None = None
    try:
        clean_name = _text(name, low=3, high=200, field_name="name")
        if clean_name is None:
            raise RegistryError("invalid_text", "A group name of 3 to 200 characters is required.")
        evidence = _text(evidence_reference, low=3, high=200, field_name="evidenceReference")
        note = _text(evidence_note, low=1, high=1000, field_name="evidenceNote")
        try:
            async with session.begin():
                if not await repo.district_exists(session, district_id):
                    raise _not_found("district")
                area = None
                if community_id is not None:
                    if await repo.community_district(session, community_id) != district_id:
                        raise RegistryError(
                            "community_outside_district",
                            "The community does not belong to the district.",
                        )
                    area = await repo.community_area(session, community_id)
                where = Jurisdiction(district_id, community_id, area)
                _require(principal, permission, where)
                classification = await repo.get_classification(session, classification_code)
                if (
                    classification is None
                    or not classification.applies_to_groups
                    or not classification.is_active
                ):
                    raise RegistryError(
                        "classification_not_for_groups",
                        "This classification does not apply to landholding groups.",
                    )
                group_id = await repo.insert_group(
                    session,
                    name=clean_name,
                    classification_code=classification.code,
                    district_id=district_id,
                    community_id=community_id,
                    evidence_reference=evidence,
                    evidence_note=note,
                    actor_subject=principal.subject,
                )
                created = await repo.get_group(session, group_id)
                assert created is not None
                await audit.record(
                    session,
                    principal,
                    "LANDHOLDING_GROUP_CREATED",
                    "SUCCESS",
                    "LANDHOLDING_GROUP",
                    group_id,
                    details={"groupRef": created.group_ref, "classification": classification.code},
                    permission=permission.value,
                    organization_id=_org(principal, permission, where),
                    district_id=district_id,
                    new_state={
                        "groupRef": created.group_ref,
                        "classification": classification.code,
                        "district": created.district_code,
                        "community": created.community_code,
                        "status": "ACTIVE",
                        "hasEvidence": evidence is not None,
                    },
                )
        except DBAPIError as exc:
            raise _db_error(exc) from None
    except DomainError as exc:
        await _refuse(
            session,
            principal,
            exc,
            "LANDHOLDING_GROUP_CREATED",
            "LANDHOLDING_GROUP",
            None,
            permission,
            district_id,
        )
        raise
    return group_id


async def _locked_group(
    session: AsyncSession, principal: Principal, group_id: UUID, permission: Capability
) -> repo.GroupRow:
    g = await repo.get_group(session, group_id, for_update=True)
    if g is None:
        raise _not_found("landholding_group")
    _require(principal, permission, _where_group(g))
    if g.status != "ACTIVE":
        raise _conflict("group_not_active", "The landholding group is not ACTIVE.")
    return g


_PARTY_ACTIONS = {
    "member": ("GROUP_MEMBER_ADDED", "GROUP_MEMBER_ENDED", "GROUP_MEMBER", "member"),
    "representative": (
        "GROUP_REPRESENTATIVE_APPOINTED",
        "GROUP_REPRESENTATIVE_ENDED",
        "GROUP_REPRESENTATIVE",
        "representative",
    ),
}


async def add_party(
    session: AsyncSession,
    principal: Principal,
    kind: str,
    group_id: UUID,
    *,
    person_id: UUID,
    category: str,
    start_date: date,
    evidence_reference: str | None,
    note: str | None,
    replaces_id: UUID | None = None,
    replacement_reason: str | None = None,
) -> UUID:
    """Add a member, or appoint a representative. `replaces_id` (representatives only) ends
    the named current representative and appoints the new one in ONE transaction, so the
    old row stays in history and is never overwritten."""
    added, ended, resource_type, _label = _PARTY_ACTIONS[kind]
    permission = Capability.GROUP_MANAGE
    district: UUID | None = None
    try:
        if replaces_id is not None and kind != "representative":
            raise RegistryError("replace_not_supported", "Only representatives are replaced.")
        start = _past_or_today(start_date, "startDate")
        evidence = _text(evidence_reference, low=3, high=200, field_name="evidenceReference")
        clean_note = _text(note, low=1, high=1000, field_name="note")
        end_reason = _reason(replacement_reason or "") if replaces_id is not None else None
        try:
            async with session.begin():
                g = await _locked_group(session, principal, group_id, permission)
                district = g.district_id
                where = _where_group(g)
                display = await repo.person_name(session, person_id)
                if display is None:
                    raise _not_found("person")
                if replaces_id is not None:
                    old = await repo.get_party(
                        session, "representative", g.id, replaces_id, for_update=True
                    )
                    if old is None:
                        raise _not_found("representative")
                    if old.status != "ACTIVE":
                        raise _conflict("already_ended", "The representative has already ended.")
                    if old.person_id == person_id:
                        raise RegistryError(
                            "same_representative", "The replacement must be a different person."
                        )
                    await repo.end_party(
                        session,
                        "representative",
                        old.id,
                        end_date=_not_before(start, old.start_date, "startDate"),
                        actor_subject=principal.subject,
                        reason=end_reason or "",
                    )
                    await audit.record(
                        session,
                        principal,
                        ended,
                        "SUCCESS",
                        resource_type,
                        old.id,
                        details={
                            "groupRef": g.group_ref,
                            "category": old.category,
                            "replaced": True,
                            "reason": end_reason,
                        },
                        permission=permission.value,
                        organization_id=_org(principal, permission, where),
                        district_id=g.district_id,
                        previous_state={"status": "ACTIVE"},
                        new_state={"status": "ENDED", "endDate": start.isoformat()},
                    )
                party_id = await repo.insert_party(
                    session,
                    kind,
                    group_id=g.id,
                    person_id=person_id,
                    category=category,
                    start_date=start,
                    evidence_reference=evidence,
                    note=clean_note,
                    actor_subject=principal.subject,
                )
                await audit.record(
                    session,
                    principal,
                    added,
                    "SUCCESS",
                    resource_type,
                    party_id,
                    details={
                        "groupRef": g.group_ref,
                        "category": category,
                        "replacesId": str(replaces_id) if replaces_id else None,
                    },
                    permission=permission.value,
                    organization_id=_org(principal, permission, where),
                    district_id=g.district_id,
                    new_state={
                        "status": "ACTIVE",
                        "category": category,
                        "startDate": start.isoformat(),
                        "hasEvidence": evidence is not None,
                    },
                )
        except DBAPIError as exc:
            raise _db_error(exc) from None
    except DomainError as exc:
        await _refuse(session, principal, exc, added, resource_type, group_id, permission, district)
        raise
    return party_id


async def end_party(
    session: AsyncSession,
    principal: Principal,
    kind: str,
    group_id: UUID,
    party_id: UUID,
    *,
    end_date: date,
    reason: str,
) -> None:
    _added, ended, resource_type, label = _PARTY_ACTIONS[kind]
    permission = Capability.GROUP_MANAGE
    district: UUID | None = None
    try:
        note = _reason(reason)
        end = _past_or_today(end_date, "endDate")
        try:
            async with session.begin():
                g = await _locked_group(session, principal, group_id, permission)
                district = g.district_id
                party = await repo.get_party(session, kind, g.id, party_id, for_update=True)
                if party is None:
                    raise _not_found(label)
                if party.status != "ACTIVE":
                    raise _conflict("already_ended", f"The {label} has already ended.")
                _not_before(end, party.start_date, "endDate")
                await repo.end_party(
                    session,
                    kind,
                    party.id,
                    end_date=end,
                    actor_subject=principal.subject,
                    reason=note,
                )
                await audit.record(
                    session,
                    principal,
                    ended,
                    "SUCCESS",
                    resource_type,
                    party.id,
                    details={"groupRef": g.group_ref, "category": party.category, "reason": note},
                    permission=permission.value,
                    organization_id=_org(principal, permission, _where_group(g)),
                    district_id=g.district_id,
                    previous_state={"status": "ACTIVE"},
                    new_state={"status": "ENDED", "endDate": end.isoformat()},
                )
        except DBAPIError as exc:
            raise _db_error(exc) from None
    except DomainError as exc:
        await _refuse(session, principal, exc, ended, resource_type, party_id, permission, district)
        raise


async def record_consent(
    session: AsyncSession,
    principal: Principal,
    group_id: UUID,
    *,
    subject_kind: str,
    land_right_id: UUID | None,
    parcel_id: UUID | None,
    subject_reference: str | None,
    respondent_kind: str,
    member_id: UUID | None,
    representative_id: UUID | None,
    response: str,
    responded_on: date,
    evidence_reference: str | None,
    note: str | None,
) -> UUID:
    """Store consent / acknowledgment EVIDENCE. Never counted; no threshold exists."""
    permission = Capability.GROUP_MANAGE
    district: UUID | None = None
    try:
        when = _past_or_today(responded_on, "respondedOn")
        reference_text = _text(subject_reference, low=3, high=120, field_name="subjectReference")
        evidence = _text(evidence_reference, low=3, high=200, field_name="evidenceReference")
        clean_note = _text(note, low=1, high=1000, field_name="note")
        expected = {
            "LAND_RIGHT": (land_right_id is not None, parcel_id is None),
            "PARCEL": (parcel_id is not None, land_right_id is None),
        }.get(subject_kind, (land_right_id is None, parcel_id is None))
        if not all(expected):
            raise RegistryError("subject_shape", "The subject fields do not match subjectKind.")
        if (respondent_kind == "MEMBER") != (member_id is not None) or (
            respondent_kind == "REPRESENTATIVE"
        ) != (representative_id is not None):
            raise RegistryError(
                "respondent_shape", "Name exactly the member or representative of respondentKind."
            )
        try:
            async with session.begin():
                g = await _locked_group(session, principal, group_id, permission)
                district = g.district_id
                # A named right or parcel must itself be inside the caller's jurisdiction.
                if land_right_id is not None:
                    right = await repo.get_right(session, land_right_id)
                    if right is None:
                        raise _not_found("land_right")
                    _require(principal, permission, _where_right(right))
                if parcel_id is not None:
                    parcel = await repo.get_parcel(session, parcel_id)
                    if parcel is None:
                        raise _not_found("parcel")
                    _require(principal, permission, _where_parcel(parcel))
                respondent_id = member_id or representative_id
                assert respondent_id is not None
                kind = "member" if member_id is not None else "representative"
                respondent = await repo.get_party(session, kind, g.id, respondent_id)
                if respondent is None:
                    raise _not_found(kind)
                if respondent.status != "ACTIVE":
                    raise _conflict("respondent_not_active", f"The {kind} is not ACTIVE.")
                consent_id = await repo.insert_consent(
                    session,
                    group_id=g.id,
                    subject_kind=subject_kind,
                    land_right_id=land_right_id,
                    parcel_id=parcel_id,
                    subject_reference=reference_text,
                    respondent_kind=respondent_kind,
                    member_id=member_id,
                    representative_id=representative_id,
                    response=response,
                    responded_on=when,
                    evidence_reference=evidence,
                    note=clean_note,
                    actor_subject=principal.subject,
                )
                await audit.record(
                    session,
                    principal,
                    "GROUP_CONSENT_RECORDED",
                    "SUCCESS",
                    "GROUP_CONSENT",
                    consent_id,
                    details={
                        "groupRef": g.group_ref,
                        "subjectKind": subject_kind,
                        "response": response,
                        "respondentKind": respondent_kind,
                    },
                    permission=permission.value,
                    organization_id=_org(principal, permission, _where_group(g)),
                    district_id=g.district_id,
                    new_state={
                        "response": response,
                        "respondedOn": when.isoformat(),
                        "hasEvidence": evidence is not None,
                    },
                )
        except DBAPIError as exc:
            raise _db_error(exc) from None
    except DomainError as exc:
        await _refuse(
            session,
            principal,
            exc,
            "GROUP_CONSENT_RECORDED",
            "GROUP_CONSENT",
            group_id,
            permission,
            district,
        )
        raise
    return consent_id


# ---------------------------------------------------------------------------
# Rights: reads
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class ParcelRights:
    parcel: repo.ParcelRow
    rights: list[repo.RightRow] | None
    restrictions: list[repo.RightRow] | None
    events: list[repo.EventRow]
    classifications: list[repo.ParcelClassificationRow] | None


async def parcel_rights(
    session: AsyncSession, principal: Principal, parcel_id: UUID
) -> ParcelRights:
    async with session.begin():
        parcel = await repo.get_parcel(session, parcel_id)
        if parcel is None:
            raise _not_found("parcel")
        where = _where_parcel(parcel)
        see_rights = principal.authz.covers(Capability.RIGHT_VIEW, where)
        see_restrictions = principal.authz.covers(Capability.RESTRICTION_VIEW, where)
        if not (see_rights or see_restrictions):
            raise _outside()
        found = await repo.parcel_rights(
            session, parcel.id, rights=see_rights, restrictions=see_restrictions
        )
        events = await repo.right_events(session, [r.id for r in found])
        classifications = (
            await repo.parcel_classifications(session, parcel.id) if see_rights else None
        )
    return ParcelRights(
        parcel=parcel,
        rights=[r for r in found if not r.is_restriction] if see_rights else None,
        restrictions=[r for r in found if r.is_restriction] if see_restrictions else None,
        events=events,
        classifications=classifications,
    )


async def find_parcel(
    session: AsyncSession, principal: Principal, parcel_ref: str
) -> repo.ParcelRow:
    """A parcel by reference inside the caller's register scope. Outside scope and not
    found give the same 404, so a lookup never confirms that another district's parcel
    exists."""
    scope = principal.authz.scope_for(Capability.RIGHT_VIEW, Capability.RESTRICTION_VIEW)
    async with session.begin():
        parcel = await repo.find_parcel_in_scope(session, parcel_ref, scope)
    if parcel is None:
        raise _not_found("parcel")
    return parcel


async def right_detail(
    session: AsyncSession, principal: Principal, right_id: UUID
) -> tuple[repo.RightRow, list[repo.EventRow]]:
    async with session.begin():
        right = await repo.get_right(session, right_id)
        if right is None:
            raise _not_found("land_right")
        needed = Capability.RESTRICTION_VIEW if right.is_restriction else Capability.RIGHT_VIEW
        if not principal.authz.has(needed):
            raise AuthorizationError("Your role does not permit this action.")
        if not principal.authz.covers(needed, _where_right(right)):
            raise _outside()
        return right, await repo.right_events(session, [right.id])


# ---------------------------------------------------------------------------
# Rights: writes
# ---------------------------------------------------------------------------
async def _holder(
    session: AsyncSession,
    principal: Principal,
    permission: Capability,
    holder_type: str | None,
    holder_id: UUID | None,
) -> tuple[UUID | None, UUID | None, UUID | None, str | None]:
    """Resolve the holder reference; a group holder must be inside the caller's scope."""
    if (holder_type is None) != (holder_id is None):
        raise RegistryError("holder_shape", "Give both holderType and holderId, or neither.")
    if holder_type is None or holder_id is None:
        return None, None, None, None
    if holder_type == "PERSON":
        if await repo.person_name(session, holder_id) is None:
            raise _not_found("person")
        return holder_id, None, None, None
    if holder_type == "INSTITUTION":
        if await repo.institution_name(session, holder_id) is None:
            raise _not_found("institution")
        return None, holder_id, None, None
    g = await repo.get_group(session, holder_id)
    if g is None:
        raise _not_found("landholding_group")
    _require(principal, permission, _where_group(g))
    if g.status != "ACTIVE":
        raise _conflict("group_not_active", "The landholding group is not ACTIVE.")
    return None, None, g.id, g.group_ref


async def register_right(
    session: AsyncSession,
    principal: Principal,
    parcel_id: UUID,
    *,
    right_type_code: str,
    holder_type: str | None,
    holder_id: UUID | None,
    effective_from: date,
    share_numerator: int | None,
    share_denominator: int | None,
    source_instrument_reference: str | None,
    note: str | None,
) -> UUID:
    permission = Capability.RIGHT_REGISTER
    district: UUID | None = None
    try:
        start = _past_or_today(effective_from, "effectiveFrom")
        instrument = _text(
            source_instrument_reference, low=3, high=200, field_name="sourceInstrumentReference"
        )
        clean_note = _text(note, low=1, high=1000, field_name="note")
        if (share_numerator is None) != (share_denominator is None):
            raise RegistryError("share_shape", "Give both share fields, or neither.")
        try:
            async with session.begin():
                parcel = await repo.get_parcel(session, parcel_id, for_update=True)
                if parcel is None:
                    raise _not_found("parcel")
                district = parcel.district_id
                where = _where_parcel(parcel)
                _require(principal, permission, where)
                rtype = await repo.get_right_type(session, right_type_code)
                if rtype is None or not rtype.is_active:
                    raise _not_found("right_type")
                if rtype.is_pr1_mirror:
                    raise RegistryError(
                        "ownership_is_pr1",
                        "OWNERSHIP rights come only from PR1 registration and transfer.",
                    )
                if rtype.is_restriction:
                    raise RegistryError(
                        "use_restriction_endpoint", "Record restrictions as restrictions."
                    )
                if parcel.status != "REGISTERED":
                    raise _conflict(
                        "register_parcel_not_registered",
                        "Rights are registered only on REGISTERED parcels.",
                    )
                num, den = share_numerator, share_denominator
                if rtype.allows_share and num is None:
                    num, den = 1, 1
                person, institution, grp, group_ref = await _holder(
                    session, principal, permission, holder_type, holder_id
                )
                right_id = await repo.insert_right(
                    session,
                    parcel_id=parcel.id,
                    right_type_code=rtype.code,
                    holder_type=holder_type,
                    person_id=person,
                    institution_id=institution,
                    landholding_group_id=grp,
                    effective_from=start,
                    share_numerator=num,
                    share_denominator=den,
                    source_instrument_reference=instrument,
                    note=clean_note,
                    actor_subject=principal.subject,
                )
                created = await repo.get_right(session, right_id)
                assert created is not None
                await audit.record(
                    session,
                    principal,
                    "LAND_RIGHT_CREATED",
                    "SUCCESS",
                    "LAND_RIGHT",
                    right_id,
                    details={
                        "rightRef": created.right_ref,
                        "parcelRef": parcel.parcel_ref,
                        "rightType": rtype.code,
                        "holderType": holder_type,
                        "groupRef": group_ref,
                    },
                    permission=permission.value,
                    organization_id=_org(principal, permission, where),
                    district_id=parcel.district_id,
                    new_state={
                        "status": "ACTIVE",
                        "rightType": rtype.code,
                        "effectiveFrom": start.isoformat(),
                        "share": None if num is None else f"{num}/{den}",
                    },
                )
            # Deferred rules (share total) are checked at COMMIT, inside this try.
        except DBAPIError as exc:
            raise _db_error(exc) from None
    except DomainError as exc:
        await _refuse(
            session, principal, exc, "LAND_RIGHT_CREATED", "LAND_RIGHT", None, permission, district
        )
        raise
    return right_id


async def _close_right(
    session: AsyncSession,
    principal: Principal,
    right_id: UUID,
    *,
    effective_to: date,
    reason: str,
    restriction: bool,
) -> None:
    permission = Capability.RESTRICTION_MANAGE if restriction else Capability.RIGHT_END
    action = "RESTRICTION_RELEASED" if restriction else "LAND_RIGHT_ENDED"
    resource_type = "RESTRICTION" if restriction else "LAND_RIGHT"
    district: UUID | None = None
    try:
        note = _reason(reason)
        end = _past_or_today(effective_to, "effectiveTo")
        try:
            async with session.begin():
                right = await repo.get_right(session, right_id, for_update=True)
                if right is None:
                    raise _not_found("land_right")
                district = right.district_id
                where = _where_right(right)
                _require(principal, permission, where)
                if right.source_ownership_interest_id is not None:
                    raise _conflict(
                        "pr1_linked_right",
                        "A PR1-linked OWNERSHIP right ends only with its PR1 ownership interest "
                        "(transfer or correction).",
                    )
                if right.is_restriction != restriction:
                    raise _conflict(
                        "use_release" if right.is_restriction else "not_a_restriction",
                        "Release restrictions; end other rights.",
                    )
                if right.status != "ACTIVE":
                    raise _conflict("already_ended", "The right is no longer ACTIVE.")
                _not_before(end, right.effective_from, "effectiveTo")
                new_status = "RELEASED" if restriction else "ENDED"
                await repo.end_right(
                    session,
                    right.id,
                    status=new_status,
                    effective_to=end,
                    actor_subject=principal.subject,
                    reason=note,
                )
                await audit.record(
                    session,
                    principal,
                    action,
                    "SUCCESS",
                    resource_type,
                    right.id,
                    details={
                        "rightRef": right.right_ref,
                        "parcelRef": right.parcel_ref,
                        "rightType": right.right_type_code,
                        "reason": note,
                    },
                    permission=permission.value,
                    organization_id=_org(principal, permission, where),
                    district_id=right.district_id,
                    previous_state={"status": "ACTIVE"},
                    new_state={"status": new_status, "effectiveTo": end.isoformat()},
                )
        except DBAPIError as exc:
            raise _db_error(exc) from None
    except DomainError as exc:
        await _refuse(
            session, principal, exc, action, resource_type, right_id, permission, district
        )
        raise


async def end_right(
    session: AsyncSession, principal: Principal, right_id: UUID, *, effective_to: date, reason: str
) -> None:
    await _close_right(
        session, principal, right_id, effective_to=effective_to, reason=reason, restriction=False
    )


async def release_restriction(
    session: AsyncSession, principal: Principal, right_id: UUID, *, effective_to: date, reason: str
) -> None:
    await _close_right(
        session, principal, right_id, effective_to=effective_to, reason=reason, restriction=True
    )


def _restriction_permission(principal: Principal, where: Jurisdiction) -> Capability:
    for p in (Capability.RESTRICTION_APPLY, Capability.RESTRICTION_MANAGE):
        if principal.authz.covers(p, where):
            return p
    if principal.authz.has_any(Capability.RESTRICTION_APPLY, Capability.RESTRICTION_MANAGE):
        raise _outside()
    raise AuthorizationError("Your role does not permit this action.")


async def record_restriction(
    session: AsyncSession,
    principal: Principal,
    parcel_id: UUID,
    *,
    right_type_code: str,
    basis: str,
    source_authority: str,
    source_reference: str,
    affected_right_id: UUID | None,
    effective_from: date,
    expires_on: date | None,
    holder_type: str | None,
    holder_id: UUID | None,
    note: str | None,
) -> UUID:
    """Record a restriction. RECORDED ONLY: it blocks nothing in PR2-M2."""
    permission = Capability.RESTRICTION_APPLY
    district: UUID | None = None
    try:
        start = _past_or_today(effective_from, "effectiveFrom")
        if expires_on is not None:
            _not_before(expires_on, start, "expiresOn")
        authority = _text(source_authority, low=3, high=200, field_name="sourceAuthority")
        reference_text = _text(source_reference, low=3, high=200, field_name="sourceReference")
        if authority is None or reference_text is None:
            raise RegistryError(
                "source_required", "A source authority and a source reference are required."
            )
        clean_note = _text(note, low=1, high=1000, field_name="note")
        try:
            async with session.begin():
                parcel = await repo.get_parcel(session, parcel_id, for_update=True)
                if parcel is None:
                    raise _not_found("parcel")
                district = parcel.district_id
                where = _where_parcel(parcel)
                permission = _restriction_permission(principal, where)
                rtype = await repo.get_right_type(session, right_type_code)
                if rtype is None or not rtype.is_active:
                    raise _not_found("right_type")
                if not rtype.is_restriction:
                    raise RegistryError(
                        "not_a_restriction_type", "This right type is not a restriction."
                    )
                if parcel.status != "REGISTERED":
                    raise _conflict(
                        "register_parcel_not_registered",
                        "Restrictions are recorded only on REGISTERED parcels.",
                    )
                affected_ref = None
                if affected_right_id is not None:
                    affected = await repo.get_right(session, affected_right_id)
                    if affected is None or affected.parcel_id != parcel.id:
                        raise _not_found("affected_right")
                    if affected.is_restriction or affected.status != "ACTIVE":
                        raise _conflict(
                            "affected_right_invalid",
                            "A restriction may name only an ACTIVE non-restriction right.",
                        )
                    affected_ref = affected.right_ref
                person, institution, grp, _ref = await _holder(
                    session, principal, permission, holder_type, holder_id
                )
                right_id = await repo.insert_right(
                    session,
                    parcel_id=parcel.id,
                    right_type_code=rtype.code,
                    holder_type=holder_type,
                    person_id=person,
                    institution_id=institution,
                    landholding_group_id=grp,
                    effective_from=start,
                    share_numerator=None,
                    share_denominator=None,
                    source_instrument_reference=reference_text,
                    note=clean_note,
                    actor_subject=principal.subject,
                )
                await repo.insert_restriction_details(
                    session,
                    right_id=right_id,
                    parcel_id=parcel.id,
                    basis=basis,
                    source_authority=authority,
                    source_reference=reference_text,
                    affected_right_id=affected_right_id,
                    expires_on=expires_on,
                )
                created = await repo.get_right(session, right_id)
                assert created is not None
                await audit.record(
                    session,
                    principal,
                    "RESTRICTION_RECORDED",
                    "SUCCESS",
                    "RESTRICTION",
                    right_id,
                    details={
                        "rightRef": created.right_ref,
                        "parcelRef": parcel.parcel_ref,
                        "rightType": rtype.code,
                        "basis": basis,
                        "affectedRightRef": affected_ref,
                        "enforcement": "RECORDED_ONLY",
                    },
                    permission=permission.value,
                    organization_id=_org(principal, permission, where),
                    district_id=parcel.district_id,
                    new_state={
                        "status": "ACTIVE",
                        "rightType": rtype.code,
                        "basis": basis,
                        "effectiveFrom": start.isoformat(),
                        "enforcement": "RECORDED_ONLY",
                    },
                )
        except DBAPIError as exc:
            raise _db_error(exc) from None
    except DomainError as exc:
        await _refuse(
            session,
            principal,
            exc,
            "RESTRICTION_RECORDED",
            "RESTRICTION",
            None,
            permission,
            district,
        )
        raise
    return right_id


async def set_parcel_classification(
    session: AsyncSession,
    principal: Principal,
    parcel_id: UUID,
    *,
    classification_code: str,
    basis_note: str,
) -> UUID:
    """End the parcel's current classification (if any) and record the new one."""
    permission = Capability.RIGHT_REGISTER
    district: UUID | None = None
    try:
        note = _text(basis_note, low=3, high=500, field_name="basisNote")
        if note is None:
            raise RegistryError(
                "basis_required", "A basis note of 3 to 500 characters is required."
            )
        try:
            async with session.begin():
                parcel = await repo.get_parcel(session, parcel_id, for_update=True)
                if parcel is None:
                    raise _not_found("parcel")
                district = parcel.district_id
                where = _where_parcel(parcel)
                _require(principal, permission, where)
                classification = await repo.get_classification(session, classification_code)
                if (
                    classification is None
                    or not classification.applies_to_parcels
                    or not classification.is_active
                ):
                    raise RegistryError(
                        "classification_not_for_parcels",
                        "This classification does not apply to parcels.",
                    )
                current = [
                    c
                    for c in await repo.parcel_classifications(session, parcel.id)
                    if c.status == "ACTIVE"
                ]
                if current and current[0].classification_code == classification.code:
                    raise _conflict("classification_unchanged", "The parcel already has it.")
                await repo.end_active_parcel_classification(
                    session, parcel.id, actor_subject=principal.subject, reason=note
                )
                new_id = await repo.insert_parcel_classification(
                    session,
                    parcel_id=parcel.id,
                    classification_code=classification.code,
                    basis_note=note,
                    actor_subject=principal.subject,
                )
                await audit.record(
                    session,
                    principal,
                    "PARCEL_CLASSIFICATION_SET",
                    "SUCCESS",
                    "PARCEL_CLASSIFICATION",
                    new_id,
                    details={"parcelRef": parcel.parcel_ref, "classification": classification.code},
                    permission=permission.value,
                    organization_id=_org(principal, permission, where),
                    district_id=parcel.district_id,
                    previous_state={
                        "classification": current[0].classification_code if current else None
                    },
                    new_state={"classification": classification.code},
                )
        except DBAPIError as exc:
            raise _db_error(exc) from None
    except DomainError as exc:
        await _refuse(
            session,
            principal,
            exc,
            "PARCEL_CLASSIFICATION_SET",
            "PARCEL_CLASSIFICATION",
            parcel_id,
            permission,
            district,
        )
        raise
    return new_id
