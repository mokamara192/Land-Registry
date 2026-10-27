"""PR2-M2 landholding groups and rights-register contracts (camelCase JSON).

Requests forbid unknown fields. Responses carry registry facts on synthetic records only:
display names of synthetic persons, references and codes. No contact data, identity
document or credential exists in these tables, so none can be returned.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

GroupStatus = Literal["ACTIVE", "INACTIVE"]
HolderType = Literal["PERSON", "INSTITUTION", "LANDHOLDING_GROUP"]
MemberCategory = Literal["MEMBER", "HOUSEHOLD_HEAD", "ELDER", "OTHER"]
RepresentativeCategory = Literal["PRIMARY", "ALTERNATE"]
ConsentSubject = Literal["LAND_RIGHT", "PARCEL", "GROUP_ADMINISTRATION", "OTHER"]
ConsentRespondent = Literal["MEMBER", "REPRESENTATIVE"]
ConsentResponse = Literal["ACKNOWLEDGED", "CONSENTED", "DECLINED"]
RestrictionBasis = Literal["COURT", "ADMINISTRATIVE", "MORTGAGE_LIEN", "GOVERNMENT_NOTICE", "OTHER"]
Reason = Field(min_length=3, max_length=500)
Evidence = Field(default=None, min_length=3, max_length=200, alias="evidenceReference")
Note = Field(default=None, max_length=1000)


class _Request(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class _Response(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------
class GroupCreateRequest(_Request):
    name: str = Field(min_length=3, max_length=200)
    classification_code: str = Field(
        alias="classificationCode", min_length=3, max_length=40, pattern=r"^[A-Z][A-Z_]{2,39}$"
    )
    district_id: UUID = Field(alias="districtId")
    community_id: UUID | None = Field(default=None, alias="communityId")
    evidence_reference: str | None = Evidence
    evidence_note: str | None = Field(default=None, max_length=1000, alias="evidenceNote")


class MemberCreateRequest(_Request):
    person_id: UUID = Field(alias="personId")
    category: MemberCategory = "MEMBER"
    start_date: date = Field(alias="startDate")
    evidence_reference: str | None = Evidence
    note: str | None = Note


class RepresentativeCreateRequest(_Request):
    person_id: UUID = Field(alias="personId")
    category: RepresentativeCategory = "PRIMARY"
    start_date: date = Field(alias="startDate")
    evidence_reference: str | None = Evidence
    note: str | None = Note
    #: End this current representative and appoint the new one in one transaction.
    replaces_representative_id: UUID | None = Field(default=None, alias="replacesRepresentativeId")
    replacement_reason: str | None = Field(
        default=None, min_length=3, max_length=500, alias="replacementReason"
    )


class EndPartyRequest(_Request):
    end_date: date = Field(alias="endDate")
    reason: str = Reason


class ConsentCreateRequest(_Request):
    subject_kind: ConsentSubject = Field(alias="subjectKind")
    land_right_id: UUID | None = Field(default=None, alias="landRightId")
    parcel_id: UUID | None = Field(default=None, alias="parcelId")
    subject_reference: str | None = Field(
        default=None, min_length=3, max_length=120, alias="subjectReference"
    )
    respondent_kind: ConsentRespondent = Field(alias="respondentKind")
    member_id: UUID | None = Field(default=None, alias="memberId")
    representative_id: UUID | None = Field(default=None, alias="representativeId")
    response: ConsentResponse
    responded_on: date = Field(alias="respondedOn")
    evidence_reference: str | None = Evidence
    note: str | None = Note


class RightCreateRequest(_Request):
    right_type_code: str = Field(
        alias="rightTypeCode", min_length=3, max_length=40, pattern=r"^[A-Z][A-Z_]{2,39}$"
    )
    holder_type: HolderType | None = Field(default=None, alias="holderType")
    holder_id: UUID | None = Field(default=None, alias="holderId")
    effective_from: date = Field(alias="effectiveFrom")
    share_numerator: int | None = Field(default=None, ge=1, le=1_000_000, alias="shareNumerator")
    share_denominator: int | None = Field(
        default=None, ge=1, le=1_000_000, alias="shareDenominator"
    )
    source_instrument_reference: str | None = Field(
        default=None, min_length=3, max_length=200, alias="sourceInstrumentReference"
    )
    note: str | None = Note


class RightEndRequest(_Request):
    effective_to: date = Field(alias="effectiveTo")
    reason: str = Reason


class RestrictionCreateRequest(_Request):
    right_type_code: str = Field(
        alias="rightTypeCode", min_length=3, max_length=40, pattern=r"^[A-Z][A-Z_]{2,39}$"
    )
    basis: RestrictionBasis
    source_authority: str = Field(min_length=3, max_length=200, alias="sourceAuthority")
    source_reference: str = Field(min_length=3, max_length=200, alias="sourceReference")
    affected_right_id: UUID | None = Field(default=None, alias="affectedRightId")
    effective_from: date = Field(alias="effectiveFrom")
    expires_on: date | None = Field(default=None, alias="expiresOn")
    holder_type: HolderType | None = Field(default=None, alias="holderType")
    holder_id: UUID | None = Field(default=None, alias="holderId")
    note: str | None = Note


class ClassificationSetRequest(_Request):
    classification_code: str = Field(
        alias="classificationCode", min_length=3, max_length=40, pattern=r"^[A-Z][A-Z_]{2,39}$"
    )
    basis_note: str = Field(min_length=3, max_length=500, alias="basisNote")


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------
class CreatedResponse(_Response):
    id: UUID


class ClassificationResponse(_Response):
    code: str
    label: str
    applies_to_parcels: bool = Field(alias="appliesToParcels")
    applies_to_groups: bool = Field(alias="appliesToGroups")
    legal_effect_note: str = Field(alias="legalEffectNote")
    is_active: bool = Field(alias="isActive")


class RightTypeResponse(_Response):
    code: str
    label: str
    category: str
    holder_rule: str = Field(alias="holderRule")
    is_restriction: bool = Field(alias="isRestriction")
    allows_share: bool = Field(alias="allowsShare")
    is_pr1_mirror: bool = Field(alias="isPr1Mirror")
    is_placeholder: bool = Field(alias="isPlaceholder")
    #: False for OWNERSHIP (PR1 mirror) and inactive types.
    registrable: bool
    legal_effect_note: str = Field(alias="legalEffectNote")


class ReferenceResponse(_Response):
    classifications: list[ClassificationResponse]
    right_types: list[RightTypeResponse] = Field(alias="rightTypes")
    notice: str
    restriction_notice: str = Field(alias="restrictionNotice")


class GroupSummaryResponse(_Response):
    id: UUID
    group_ref: str = Field(alias="groupRef")
    name: str
    classification_code: str = Field(alias="classificationCode")
    district_code: str = Field(alias="districtCode")
    community_code: str | None = Field(default=None, alias="communityCode")
    status: GroupStatus
    active_members: int = Field(alias="activeMembers")
    active_representatives: int = Field(alias="activeRepresentatives")
    created_at: datetime = Field(alias="createdAt")


class GroupListResponse(_Response):
    items: list[GroupSummaryResponse]
    page: int
    page_size: int = Field(alias="pageSize")
    total: int
    notice: str


class PartyResponse(_Response):
    id: UUID
    person_id: UUID = Field(alias="personId")
    display_name: str = Field(alias="displayName")
    category: str
    start_date: date = Field(alias="startDate")
    end_date: date | None = Field(default=None, alias="endDate")
    status: str
    evidence_reference: str | None = Field(default=None, alias="evidenceReference")
    note: str | None = None
    created_by: str = Field(alias="createdBy")
    created_at: datetime = Field(alias="createdAt")
    ended_at: datetime | None = Field(default=None, alias="endedAt")
    ended_by: str | None = Field(default=None, alias="endedBy")
    end_reason: str | None = Field(default=None, alias="endReason")


class ConsentResponseModel(_Response):
    id: UUID
    subject_kind: str = Field(alias="subjectKind")
    right_ref: str | None = Field(default=None, alias="rightRef")
    parcel_ref: str | None = Field(default=None, alias="parcelRef")
    subject_reference: str | None = Field(default=None, alias="subjectReference")
    respondent_kind: str = Field(alias="respondentKind")
    respondent_name: str = Field(alias="respondentName")
    response: str
    responded_on: date = Field(alias="respondedOn")
    evidence_reference: str | None = Field(default=None, alias="evidenceReference")
    note: str | None = None
    recorded_by: str = Field(alias="recordedBy")
    recorded_at: datetime = Field(alias="recordedAt")


class HistoryEntryResponse(_Response):
    at: datetime
    effective_on: date | None = Field(default=None, alias="effectiveOn")
    kind: str
    subject: str
    actor: str
    reason: str | None = None


class RightEventResponse(_Response):
    id: UUID
    land_right_id: UUID = Field(alias="landRightId")
    event_type: str = Field(alias="eventType")
    effective_on: date = Field(alias="effectiveOn")
    occurred_at: datetime = Field(alias="occurredAt")
    recorded_at: datetime = Field(alias="recordedAt")
    recorded_by: str = Field(alias="recordedBy")
    origin: str
    reason: str | None = None


class RestrictionFactsResponse(_Response):
    basis: str
    source_authority: str = Field(alias="sourceAuthority")
    source_reference: str = Field(alias="sourceReference")
    affected_right_id: UUID | None = Field(default=None, alias="affectedRightId")
    affected_right_ref: str | None = Field(default=None, alias="affectedRightRef")
    expires_on: date | None = Field(default=None, alias="expiresOn")
    #: Always RECORDED_ONLY in PR2-M2: nothing is blocked by a restriction.
    enforcement: str


class RightResponse(_Response):
    id: UUID
    right_ref: str = Field(alias="rightRef")
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    right_type_code: str = Field(alias="rightTypeCode")
    right_type_label: str = Field(alias="rightTypeLabel")
    category: str
    is_restriction: bool = Field(alias="isRestriction")
    holder_type: str | None = Field(default=None, alias="holderType")
    holder_id: UUID | None = Field(default=None, alias="holderId")
    holder_name: str | None = Field(default=None, alias="holderName")
    holder_ref: str | None = Field(default=None, alias="holderRef")
    status: str
    effective_from: date = Field(alias="effectiveFrom")
    effective_to: date | None = Field(default=None, alias="effectiveTo")
    share_numerator: int | None = Field(default=None, alias="shareNumerator")
    share_denominator: int | None = Field(default=None, alias="shareDenominator")
    pr1_interest_type: str | None = Field(default=None, alias="pr1InterestType")
    pr1_ownership_interest_id: UUID | None = Field(default=None, alias="pr1OwnershipInterestId")
    origin: str
    source_instrument_reference: str | None = Field(default=None, alias="sourceInstrumentReference")
    note: str | None = None
    created_by: str = Field(alias="createdBy")
    created_at: datetime = Field(alias="createdAt")
    ended_at: datetime | None = Field(default=None, alias="endedAt")
    ended_by: str | None = Field(default=None, alias="endedBy")
    end_reason: str | None = Field(default=None, alias="endReason")
    restriction: RestrictionFactsResponse | None = None


class ParcelClassificationResponse(_Response):
    id: UUID
    classification_code: str = Field(alias="classificationCode")
    label: str
    status: str
    basis_note: str = Field(alias="basisNote")
    created_by: str = Field(alias="createdBy")
    created_at: datetime = Field(alias="createdAt")
    ended_at: datetime | None = Field(default=None, alias="endedAt")
    end_reason: str | None = Field(default=None, alias="endReason")


class GroupDetailResponse(_Response):
    id: UUID
    group_ref: str = Field(alias="groupRef")
    name: str
    classification_code: str = Field(alias="classificationCode")
    district_id: UUID = Field(alias="districtId")
    district_code: str = Field(alias="districtCode")
    community_id: UUID | None = Field(default=None, alias="communityId")
    community_code: str | None = Field(default=None, alias="communityCode")
    status: GroupStatus
    evidence_reference: str | None = Field(default=None, alias="evidenceReference")
    evidence_note: str | None = Field(default=None, alias="evidenceNote")
    created_by: str = Field(alias="createdBy")
    created_at: datetime = Field(alias="createdAt")
    members: list[PartyResponse]
    representatives: list[PartyResponse]
    consents: list[ConsentResponseModel]
    #: Rights held by the group on parcels inside the caller's right:view scope (null when
    #: the caller holds no right:view).
    held_rights: list[RightResponse] | None = Field(default=None, alias="heldRights")
    history: list[HistoryEntryResponse]
    notice: str
    consent_notice: str = Field(alias="consentNotice")


class ParcelRightsResponse(_Response):
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    parcel_status: str = Field(alias="parcelStatus")
    district_code: str | None = Field(default=None, alias="districtCode")
    #: Null when the caller may not see rights (only restrictions), and vice versa.
    rights: list[RightResponse] | None = None
    restrictions: list[RightResponse] | None = None
    classifications: list[ParcelClassificationResponse] | None = None
    events: list[RightEventResponse]
    notice: str
    restriction_notice: str = Field(alias="restrictionNotice")


class RightDetailResponse(_Response):
    right: RightResponse
    events: list[RightEventResponse]
    notice: str
    restriction_notice: str = Field(alias="restrictionNotice")


class ParcelLookupResponse(_Response):
    id: UUID
    parcel_ref: str = Field(alias="parcelRef")
    status: str
    district_code: str | None = Field(default=None, alias="districtCode")


class PersonOptionResponse(_Response):
    id: UUID
    display_name: str = Field(alias="displayName")


class PersonSearchResponse(_Response):
    items: list[PersonOptionResponse]
