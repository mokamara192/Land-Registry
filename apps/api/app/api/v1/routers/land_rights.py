"""PR2-M2 landholding groups and the land-rights register (staff only).

Every route is guarded by `permission_guard` with the record's jurisdiction resolved from
its first path id; lists and searches are filtered in SQL by the caller's scope. Citizens,
surveyors and the public hold none of these permissions. Restrictions are RECORDED ONLY:
no route here, and nothing else in PR2-M2, blocks a transaction because of one.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.guards import permission_guard
from app.authz.resolver import ResourceKind
from app.core.security import Principal
from app.db.session import get_session
from app.repositories import land_rights as repo
from app.schemas.land_rights import (
    ClassificationResponse,
    ClassificationSetRequest,
    ConsentCreateRequest,
    ConsentResponseModel,
    CreatedResponse,
    EndPartyRequest,
    GroupCreateRequest,
    GroupDetailResponse,
    GroupListResponse,
    GroupStatus,
    GroupSummaryResponse,
    HistoryEntryResponse,
    MemberCreateRequest,
    ParcelClassificationResponse,
    ParcelLookupResponse,
    ParcelRightsResponse,
    PartyResponse,
    PersonOptionResponse,
    PersonSearchResponse,
    ReferenceResponse,
    RepresentativeCreateRequest,
    RestrictionCreateRequest,
    RestrictionFactsResponse,
    RightCreateRequest,
    RightDetailResponse,
    RightEndRequest,
    RightEventResponse,
    RightResponse,
    RightTypeResponse,
)
from app.services import land_rights as service
from app.services.authorization import Capability

router = APIRouter(prefix="/api/v1", tags=["land-rights-register"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
C = Capability

_AUTH: dict[int | str, dict[str, str]] = {
    401: {"description": "Not authenticated."},
    403: {"description": "Permission missing or outside jurisdiction."},
}
_READ: dict[int | str, dict[str, str]] = {**_AUTH, 404: {"description": "Not found."}}
_WRITE: dict[int | str, dict[str, str]] = {
    **_READ,
    409: {"description": "Not ACTIVE, already ended, duplicate, or share total exceeded."},
    422: {"description": "Invalid type, holder, share, date or text."},
}

ReferenceReader = Annotated[
    Principal,
    Depends(
        permission_guard(
            "LAND_REGISTER_REFERENCE_VIEWED",
            "LAND_RIGHT",
            C.GROUP_VIEW,
            C.RIGHT_VIEW,
            C.RESTRICTION_VIEW,
        )
    ),
]
GroupReader = Annotated[
    Principal,
    Depends(permission_guard("LANDHOLDING_GROUP_VIEWED", "LANDHOLDING_GROUP", C.GROUP_VIEW)),
]
GroupCreator = Annotated[
    Principal,
    Depends(permission_guard("LANDHOLDING_GROUP_CREATED", "LANDHOLDING_GROUP", C.GROUP_MANAGE)),
]
MemberManager = Annotated[
    Principal, Depends(permission_guard("GROUP_MEMBER_MANAGED", "GROUP_MEMBER", C.GROUP_MANAGE))
]
RepresentativeManager = Annotated[
    Principal,
    Depends(
        permission_guard("GROUP_REPRESENTATIVE_MANAGED", "GROUP_REPRESENTATIVE", C.GROUP_MANAGE)
    ),
]
ConsentManager = Annotated[
    Principal, Depends(permission_guard("GROUP_CONSENT_RECORDED", "GROUP_CONSENT", C.GROUP_MANAGE))
]
RegisterParcelFinder = Annotated[
    Principal,
    Depends(
        permission_guard("PARCEL_RIGHTS_LOOKUP", "LAND_RIGHT", C.RIGHT_VIEW, C.RESTRICTION_VIEW)
    ),
]
PersonSearcher = Annotated[
    Principal,
    Depends(permission_guard("PERSON_SEARCHED", "LAND_RIGHT", C.GROUP_MANAGE, C.RIGHT_REGISTER)),
]
ParcelRightsReader = Annotated[
    Principal,
    Depends(
        permission_guard(
            "PARCEL_RIGHTS_VIEWED",
            "LAND_RIGHT",
            C.RIGHT_VIEW,
            C.RESTRICTION_VIEW,
            kind=ResourceKind.PARCEL,
        )
    ),
]
RightReader = Annotated[
    Principal,
    Depends(permission_guard("LAND_RIGHT_VIEWED", "LAND_RIGHT", C.RIGHT_VIEW, C.RESTRICTION_VIEW)),
]
RightRegistrar = Annotated[
    Principal,
    Depends(
        permission_guard(
            "LAND_RIGHT_CREATED", "LAND_RIGHT", C.RIGHT_REGISTER, kind=ResourceKind.PARCEL
        )
    ),
]
RightEnder = Annotated[
    Principal, Depends(permission_guard("LAND_RIGHT_ENDED", "LAND_RIGHT", C.RIGHT_END))
]
RestrictionRecorder = Annotated[
    Principal,
    Depends(
        permission_guard(
            "RESTRICTION_RECORDED",
            "RESTRICTION",
            C.RESTRICTION_APPLY,
            C.RESTRICTION_MANAGE,
            kind=ResourceKind.PARCEL,
        )
    ),
]
RestrictionReleaser = Annotated[
    Principal,
    Depends(
        permission_guard(
            "RESTRICTION_RELEASED",
            "RESTRICTION",
            C.RESTRICTION_MANAGE,
            kind=ResourceKind.LAND_RIGHT,
        )
    ),
]
ClassificationSetter = Annotated[
    Principal,
    Depends(
        permission_guard("PARCEL_CLASSIFICATION_SET", "PARCEL_CLASSIFICATION", C.RIGHT_REGISTER)
    ),
]


# ---------------------------------------------------------------------------
# Mapping
# ---------------------------------------------------------------------------
def _party(p: repo.PartyRow) -> PartyResponse:
    return PartyResponse(
        id=p.id,
        personId=p.person_id,
        displayName=p.display_name,
        category=p.category,
        startDate=p.start_date,
        endDate=p.end_date,
        status=p.status,
        evidenceReference=p.evidence_reference,
        note=p.note,
        createdBy=p.created_by_subject,
        createdAt=p.created_at,
        endedAt=p.ended_at,
        endedBy=p.ended_by_subject,
        endReason=p.end_reason,
    )


def _right(r: repo.RightRow) -> RightResponse:
    restriction = None
    if r.is_restriction and r.basis is not None:
        restriction = RestrictionFactsResponse(
            basis=r.basis,
            sourceAuthority=r.source_authority or "",
            sourceReference=r.source_reference or "",
            affectedRightId=r.affected_right_id,
            affectedRightRef=r.affected_right_ref,
            expiresOn=r.expires_on,
            enforcement=r.enforcement or "RECORDED_ONLY",
        )
    return RightResponse(
        id=r.id,
        rightRef=r.right_ref,
        parcelId=r.parcel_id,
        parcelRef=r.parcel_ref,
        rightTypeCode=r.right_type_code,
        rightTypeLabel=r.right_type_label,
        category=r.category,
        isRestriction=r.is_restriction,
        holderType=r.holder_type,
        holderId=r.person_id or r.institution_id or r.landholding_group_id,
        holderName=r.holder_name,
        holderRef=r.holder_ref,
        status=r.status,
        effectiveFrom=r.effective_from,
        effectiveTo=r.effective_to,
        shareNumerator=r.share_numerator,
        shareDenominator=r.share_denominator,
        pr1InterestType=r.pr1_interest_type,
        pr1OwnershipInterestId=r.source_ownership_interest_id,
        origin=r.origin,
        sourceInstrumentReference=r.source_instrument_reference,
        note=r.note,
        createdBy=r.created_by_subject,
        createdAt=r.created_at,
        endedAt=r.ended_at,
        endedBy=r.ended_by_subject,
        endReason=r.end_reason,
        restriction=restriction,
    )


def _event(e: repo.EventRow) -> RightEventResponse:
    return RightEventResponse(
        id=e.id,
        landRightId=e.land_right_id,
        eventType=e.event_type,
        effectiveOn=e.effective_on,
        occurredAt=e.occurred_at,
        recordedAt=e.recorded_at,
        recordedBy=e.recorded_by_subject,
        origin=e.origin,
        reason=e.reason,
    )


# ---------------------------------------------------------------------------
# Reference data and person search
# ---------------------------------------------------------------------------
@router.get(
    "/land-register/reference",
    response_model=ReferenceResponse,
    summary="Landholding classifications and right types",
    responses=_AUTH,
)
async def reference(_p: ReferenceReader, session: SessionDependency) -> ReferenceResponse:
    ref = await service.reference(session)
    return ReferenceResponse(
        classifications=[
            ClassificationResponse(
                code=c.code,
                label=c.label,
                appliesToParcels=c.applies_to_parcels,
                appliesToGroups=c.applies_to_groups,
                legalEffectNote=c.legal_effect_note,
                isActive=c.is_active,
            )
            for c in ref.classifications
        ],
        rightTypes=[
            RightTypeResponse(
                code=t.code,
                label=t.label,
                category=t.category,
                holderRule=t.holder_rule,
                isRestriction=t.is_restriction,
                allowsShare=t.allows_share,
                isPr1Mirror=t.is_pr1_mirror,
                isPlaceholder=t.is_placeholder,
                registrable=t.is_active and not t.is_pr1_mirror,
                legalEffectNote=t.legal_effect_note,
            )
            for t in ref.right_types
        ],
        notice=service.REGISTER_NOTICE,
        restrictionNotice=service.RESTRICTION_NOTICE,
    )


@router.get(
    "/land-register/parcels",
    response_model=ParcelLookupResponse,
    summary="Find a parcel by reference inside the caller's register jurisdiction",
    responses=_READ,
)
async def find_parcel(
    principal: RegisterParcelFinder,
    session: SessionDependency,
    ref: Annotated[str, Query(pattern=r"^SL-[A-Z]{2,6}-[0-9]{6}$")],
) -> ParcelLookupResponse:
    p = await service.find_parcel(session, principal, ref)
    return ParcelLookupResponse(
        id=p.id, parcelRef=p.parcel_ref, status=p.status, districtCode=p.district_code
    )


@router.get(
    "/land-register/persons",
    response_model=PersonSearchResponse,
    summary="Synthetic persons linked to a record in the caller's jurisdiction",
    responses=_AUTH,
)
async def persons(
    principal: PersonSearcher,
    session: SessionDependency,
    q: Annotated[str, Query(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9 .'-]{2,64}$")],
) -> PersonSearchResponse:
    found = await service.search_persons(session, principal, query=q, limit=20)
    return PersonSearchResponse(
        items=[PersonOptionResponse(id=p.id, displayName=p.display_name) for p in found]
    )


# ---------------------------------------------------------------------------
# Landholding groups
# ---------------------------------------------------------------------------
@router.get(
    "/landholding-groups",
    response_model=GroupListResponse,
    summary="Landholding groups in the caller's jurisdiction",
    responses=_AUTH,
)
async def list_groups(
    principal: GroupReader,
    session: SessionDependency,
    q: Annotated[str | None, Query(max_length=64, pattern=r"^[A-Za-z0-9 .'-]{1,64}$")] = None,
    group_status: Annotated[GroupStatus | None, Query(alias="status")] = None,
    classification: Annotated[str | None, Query(pattern=r"^[A-Z][A-Z_]{2,39}$")] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 25,
) -> GroupListResponse:
    rows, total = await service.list_groups(
        session,
        principal,
        query=q,
        status_filter=group_status,
        classification=classification,
        page=page,
        page_size=page_size,
    )
    return GroupListResponse(
        items=[
            GroupSummaryResponse(
                id=g.id,
                groupRef=g.group_ref,
                name=g.name,
                classificationCode=g.classification_code,
                districtCode=g.district_code,
                communityCode=g.community_code,
                status=g.status,  # type: ignore[arg-type]
                activeMembers=g.active_members,
                activeRepresentatives=g.active_representatives,
                createdAt=g.created_at,
            )
            for g in rows
        ],
        page=page,
        pageSize=page_size,
        total=total,
        notice=service.GROUP_NOTICE,
    )


@router.post(
    "/landholding-groups",
    response_model=CreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a synthetic landholding group",
    responses=_WRITE,
)
async def create_group(
    body: GroupCreateRequest, principal: GroupCreator, session: SessionDependency
) -> CreatedResponse:
    group_id = await service.create_group(
        session,
        principal,
        name=body.name,
        classification_code=body.classification_code,
        district_id=body.district_id,
        community_id=body.community_id,
        evidence_reference=body.evidence_reference,
        evidence_note=body.evidence_note,
    )
    return CreatedResponse(id=group_id)


@router.get(
    "/landholding-groups/{group_id}",
    response_model=GroupDetailResponse,
    summary="A group with its members, representatives, consent evidence and history",
    responses=_READ,
)
async def group_detail(
    group_id: UUID, principal: GroupReader, session: SessionDependency
) -> GroupDetailResponse:
    d = await service.group_detail(session, principal, group_id)
    g = d.group
    return GroupDetailResponse(
        id=g.id,
        groupRef=g.group_ref,
        name=g.name,
        classificationCode=g.classification_code,
        districtId=g.district_id,
        districtCode=g.district_code,
        communityId=g.community_id,
        communityCode=g.community_code,
        status=g.status,  # type: ignore[arg-type]
        evidenceReference=g.evidence_reference,
        evidenceNote=g.evidence_note,
        createdBy=g.created_by_subject,
        createdAt=g.created_at,
        members=[_party(m) for m in d.members],
        representatives=[_party(r) for r in d.representatives],
        consents=[
            ConsentResponseModel(
                id=c.id,
                subjectKind=c.subject_kind,
                rightRef=c.right_ref,
                parcelRef=c.parcel_ref,
                subjectReference=c.subject_reference,
                respondentKind=c.respondent_kind,
                respondentName=c.respondent_name,
                response=c.response,
                respondedOn=c.responded_on,
                evidenceReference=c.evidence_reference,
                note=c.note,
                recordedBy=c.recorded_by_subject,
                recordedAt=c.recorded_at,
            )
            for c in d.consents
        ],
        heldRights=None if d.held_rights is None else [_right(r) for r in d.held_rights],
        history=[
            HistoryEntryResponse(
                at=h.at,
                effectiveOn=h.effective_on,
                kind=h.kind,
                subject=h.subject,
                actor=h.actor,
                reason=h.reason,
            )
            for h in d.history
        ],
        notice=service.GROUP_NOTICE,
        consentNotice=service.CONSENT_NOTICE,
    )


@router.post(
    "/landholding-groups/{group_id}/members",
    response_model=CreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a member (historised)",
    responses=_WRITE,
)
async def add_member(
    group_id: UUID, body: MemberCreateRequest, principal: MemberManager, session: SessionDependency
) -> CreatedResponse:
    member_id = await service.add_party(
        session,
        principal,
        "member",
        group_id,
        person_id=body.person_id,
        category=body.category,
        start_date=body.start_date,
        evidence_reference=body.evidence_reference,
        note=body.note,
    )
    return CreatedResponse(id=member_id)


@router.post(
    "/landholding-groups/{group_id}/members/{member_id}/end",
    response_model=CreatedResponse,
    summary="End a membership (the row stays in history)",
    responses=_WRITE,
)
async def end_member(
    group_id: UUID,
    member_id: UUID,
    body: EndPartyRequest,
    principal: MemberManager,
    session: SessionDependency,
) -> CreatedResponse:
    await service.end_party(
        session,
        principal,
        "member",
        group_id,
        member_id,
        end_date=body.end_date,
        reason=body.reason,
    )
    return CreatedResponse(id=member_id)


@router.post(
    "/landholding-groups/{group_id}/representatives",
    response_model=CreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Appoint a representative, optionally replacing the current one atomically",
    responses=_WRITE,
)
async def appoint_representative(
    group_id: UUID,
    body: RepresentativeCreateRequest,
    principal: RepresentativeManager,
    session: SessionDependency,
) -> CreatedResponse:
    representative_id = await service.add_party(
        session,
        principal,
        "representative",
        group_id,
        person_id=body.person_id,
        category=body.category,
        start_date=body.start_date,
        evidence_reference=body.evidence_reference,
        note=body.note,
        replaces_id=body.replaces_representative_id,
        replacement_reason=body.replacement_reason,
    )
    return CreatedResponse(id=representative_id)


@router.post(
    "/landholding-groups/{group_id}/representatives/{representative_id}/end",
    response_model=CreatedResponse,
    summary="End a representative (the row stays in history)",
    responses=_WRITE,
)
async def end_representative(
    group_id: UUID,
    representative_id: UUID,
    body: EndPartyRequest,
    principal: RepresentativeManager,
    session: SessionDependency,
) -> CreatedResponse:
    await service.end_party(
        session,
        principal,
        "representative",
        group_id,
        representative_id,
        end_date=body.end_date,
        reason=body.reason,
    )
    return CreatedResponse(id=representative_id)


@router.post(
    "/landholding-groups/{group_id}/consent-records",
    response_model=CreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record consent / acknowledgment evidence (never counted)",
    responses=_WRITE,
)
async def record_consent(
    group_id: UUID,
    body: ConsentCreateRequest,
    principal: ConsentManager,
    session: SessionDependency,
) -> CreatedResponse:
    consent_id = await service.record_consent(
        session,
        principal,
        group_id,
        subject_kind=body.subject_kind,
        land_right_id=body.land_right_id,
        parcel_id=body.parcel_id,
        subject_reference=body.subject_reference,
        respondent_kind=body.respondent_kind,
        member_id=body.member_id,
        representative_id=body.representative_id,
        response=body.response,
        responded_on=body.responded_on,
        evidence_reference=body.evidence_reference,
        note=body.note,
    )
    return CreatedResponse(id=consent_id)


# ---------------------------------------------------------------------------
# Rights register
# ---------------------------------------------------------------------------
@router.get(
    "/parcels/{parcel_id}/land-rights",
    response_model=ParcelRightsResponse,
    summary="A parcel's rights, restrictions, classification and history",
    responses=_READ,
)
async def parcel_rights(
    parcel_id: UUID, principal: ParcelRightsReader, session: SessionDependency
) -> ParcelRightsResponse:
    d = await service.parcel_rights(session, principal, parcel_id)
    return ParcelRightsResponse(
        parcelId=d.parcel.id,
        parcelRef=d.parcel.parcel_ref,
        parcelStatus=d.parcel.status,
        districtCode=d.parcel.district_code,
        rights=None if d.rights is None else [_right(r) for r in d.rights],
        restrictions=None if d.restrictions is None else [_right(r) for r in d.restrictions],
        classifications=None
        if d.classifications is None
        else [
            ParcelClassificationResponse(
                id=c.id,
                classificationCode=c.classification_code,
                label=c.label,
                status=c.status,
                basisNote=c.basis_note,
                createdBy=c.created_by_subject,
                createdAt=c.created_at,
                endedAt=c.ended_at,
                endReason=c.end_reason,
            )
            for c in d.classifications
        ],
        events=[_event(e) for e in d.events],
        notice=service.REGISTER_NOTICE,
        restrictionNotice=service.RESTRICTION_NOTICE,
    )


@router.post(
    "/parcels/{parcel_id}/land-rights",
    response_model=CreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a right (never OWNERSHIP, which mirrors PR1)",
    responses=_WRITE,
)
async def register_right(
    parcel_id: UUID,
    body: RightCreateRequest,
    principal: RightRegistrar,
    session: SessionDependency,
) -> CreatedResponse:
    right_id = await service.register_right(
        session,
        principal,
        parcel_id,
        right_type_code=body.right_type_code,
        holder_type=body.holder_type,
        holder_id=body.holder_id,
        effective_from=body.effective_from,
        share_numerator=body.share_numerator,
        share_denominator=body.share_denominator,
        source_instrument_reference=body.source_instrument_reference,
        note=body.note,
    )
    return CreatedResponse(id=right_id)


@router.post(
    "/parcels/{parcel_id}/restrictions",
    response_model=CreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a restriction (RECORDED ONLY: not enforced until PR2-M5)",
    responses=_WRITE,
)
async def record_restriction(
    parcel_id: UUID,
    body: RestrictionCreateRequest,
    principal: RestrictionRecorder,
    session: SessionDependency,
) -> CreatedResponse:
    right_id = await service.record_restriction(
        session,
        principal,
        parcel_id,
        right_type_code=body.right_type_code,
        basis=body.basis,
        source_authority=body.source_authority,
        source_reference=body.source_reference,
        affected_right_id=body.affected_right_id,
        effective_from=body.effective_from,
        expires_on=body.expires_on,
        holder_type=body.holder_type,
        holder_id=body.holder_id,
        note=body.note,
    )
    return CreatedResponse(id=right_id)


@router.post(
    "/parcels/{parcel_id}/landholding-classification",
    response_model=CreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Set the parcel's landholding classification (historised)",
    responses=_WRITE,
)
async def set_classification(
    parcel_id: UUID,
    body: ClassificationSetRequest,
    principal: ClassificationSetter,
    session: SessionDependency,
) -> CreatedResponse:
    new_id = await service.set_parcel_classification(
        session,
        principal,
        parcel_id,
        classification_code=body.classification_code,
        basis_note=body.basis_note,
    )
    return CreatedResponse(id=new_id)


@router.get(
    "/land-rights/{right_id}",
    response_model=RightDetailResponse,
    summary="One right or restriction with its history",
    responses=_READ,
)
async def right_detail(
    right_id: UUID, principal: RightReader, session: SessionDependency
) -> RightDetailResponse:
    right, events = await service.right_detail(session, principal, right_id)
    return RightDetailResponse(
        right=_right(right),
        events=[_event(e) for e in events],
        notice=service.REGISTER_NOTICE,
        restrictionNotice=service.RESTRICTION_NOTICE,
    )


@router.post(
    "/land-rights/{right_id}/end",
    response_model=CreatedResponse,
    summary="End a registered right (never a PR1-linked OWNERSHIP right)",
    responses=_WRITE,
)
async def end_right(
    right_id: UUID, body: RightEndRequest, principal: RightEnder, session: SessionDependency
) -> CreatedResponse:
    await service.end_right(
        session, principal, right_id, effective_to=body.effective_to, reason=body.reason
    )
    return CreatedResponse(id=right_id)


@router.post(
    "/land-rights/{right_id}/release",
    response_model=CreatedResponse,
    summary="Release a recorded restriction",
    responses=_WRITE,
)
async def release_restriction(
    right_id: UUID,
    body: RightEndRequest,
    principal: RestrictionReleaser,
    session: SessionDependency,
) -> CreatedResponse:
    await service.release_restriction(
        session, principal, right_id, effective_to=body.effective_to, reason=body.reason
    )
    return CreatedResponse(id=right_id)
