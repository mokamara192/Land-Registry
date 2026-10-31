"""PR1-M6 officer review and registration contracts.

Officer responses are separate from citizen and surveyor responses on purpose:
internal notes, actor subjects and audit details appear here only. Request
models forbid unknown fields, so a client cannot supply geometry, area, a
parcel reference, an owner or a status: the server decides all of them.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.blockchain import LedgerStatus
from app.schemas.gis import SYNTHETIC_NOTICE, GeometryValidationResponse, SurveyPointResponse

REVIEW_NOTICE = (
    "PROTOTYPE — officer decisions here are prototype workflow records. A REGISTERED "
    "parcel is a synthetic prototype record, not a legally binding Sierra Leone land title. "
    "Its ledger anchor (PR1-M7) is integrity evidence only and has no legal effect."
)

ReviewStatus = Literal[
    "SUBMITTED",
    "UNDER_REVIEW",
    "SURVEY_CORRECTION_REQUESTED",
    "SURVEY_ACCEPTED",
    "REGISTERED",
    "REJECTED",
]
InitialInterestType = Literal["FREEHOLD_SOLE", "LEASEHOLD", "CUSTOMARY"]


class _Request(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class _Response(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------
class StartReviewRequest(_Request):
    expected_version: int = Field(alias="expectedVersion", ge=1)


class SurveyDecisionRequest(_Request):
    expected_application_version: int = Field(alias="expectedApplicationVersion", ge=1)
    expected_survey_version: int = Field(alias="expectedSurveyVersion", ge=1)
    reason: str | None = Field(
        default=None,
        max_length=2000,
        description="Shared with the surveyor; required to reject or request correction.",
    )
    internal_note: str | None = Field(
        default=None, alias="internalNote", max_length=2000, description="Officer-only note."
    )


class ApproveRegistrationRequest(_Request):
    expected_version: int = Field(alias="expectedVersion", ge=1)
    interest_type: InitialInterestType = Field(
        alias="interestType",
        description="Initial single-applicant interest. Placeholder vocabulary. "
        "LEGAL VALIDATION REQUIRED.",
    )
    approval_note: str | None = Field(default=None, alias="approvalNote", max_length=2000)
    internal_note: str | None = Field(default=None, alias="internalNote", max_length=2000)


class RejectRegistrationRequest(_Request):
    expected_version: int = Field(alias="expectedVersion", ge=1)
    reason: str | None = Field(
        default=None, max_length=2000, description="Shown to the citizen. Required."
    )
    internal_note: str | None = Field(default=None, alias="internalNote", max_length=2000)


# ---------------------------------------------------------------------------
# Queue
# ---------------------------------------------------------------------------
class QueueItemResponse(_Response):
    id: UUID
    reference_no: str = Field(alias="referenceNo")
    status: ReviewStatus
    version: int
    district_code: str | None = Field(default=None, alias="districtCode")
    community_code: str | None = Field(default=None, alias="communityCode")
    submitted_at: datetime | None = Field(default=None, alias="submittedAt")
    updated_at: datetime = Field(alias="updatedAt")
    survey_count: int = Field(alias="surveyCount")
    latest_survey_id: UUID | None = Field(default=None, alias="latestSurveyId")
    latest_survey_status: str | None = Field(default=None, alias="latestSurveyStatus")


class QueueResponse(_Response):
    items: list[QueueItemResponse]
    page: int
    page_size: int = Field(alias="pageSize")
    total: int
    notice: str = REVIEW_NOTICE


# ---------------------------------------------------------------------------
# Application review
# ---------------------------------------------------------------------------
class ApplicantSnapshotResponse(_Response):
    name: str | None
    contact_email: str | None = Field(alias="contactEmail")
    contact_phone: str | None = Field(alias="contactPhone")
    submitted_at: datetime | None = Field(alias="submittedAt")


class ReviewDocumentResponse(_Response):
    id: UUID
    document_type: str = Field(alias="documentType")
    version_no: int = Field(alias="versionNo")
    original_filename: str = Field(alias="originalFilename")
    content_type: str = Field(alias="contentType")
    size_bytes: int = Field(alias="sizeBytes")
    sha256: str
    status: str
    uploaded_at: datetime = Field(alias="uploadedAt")


class ReviewSurveySummaryResponse(_Response):
    id: UUID
    revision: int
    capture_version: int = Field(alias="captureVersion")
    status: str
    survey_purpose: str = Field(alias="surveyPurpose")
    capture_method: str = Field(alias="captureMethod")
    assigned_surveyor_subject: str = Field(alias="assignedSurveyorSubject")
    supersedes_survey_id: UUID | None = Field(default=None, alias="supersedesSurveyId")
    point_count: int = Field(alias="pointCount")
    photo_count: int = Field(alias="photoCount")
    submitted_at: datetime | None = Field(default=None, alias="submittedAt")
    created_at: datetime = Field(alias="createdAt")


class SurveyReviewRecordResponse(_Response):
    id: UUID
    survey_id: UUID = Field(alias="surveyId")
    decision: Literal["ACCEPTED", "REJECTED", "CORRECTION_REQUESTED"]
    survey_revision: int = Field(alias="surveyRevision")
    survey_capture_version: int = Field(alias="surveyCaptureVersion")
    area_sqm: float | None = Field(default=None, alias="areaSqm")
    perimeter_m: float | None = Field(default=None, alias="perimeterM")
    measurement_srid: int | None = Field(default=None, alias="measurementSrid")
    accepted_geometry: dict[str, Any] | None = Field(default=None, alias="acceptedGeometry")
    reason: str | None = None
    internal_note: str | None = Field(default=None, alias="internalNote")
    successor_survey_id: UUID | None = Field(default=None, alias="successorSurveyId")
    decided_by_subject: str = Field(alias="decidedBySubject")
    decided_at: datetime = Field(alias="decidedAt")


class RegistrationDecisionResponse(_Response):
    id: UUID
    decision: Literal["APPROVED", "REJECTED"]
    survey_id: UUID | None = Field(default=None, alias="surveyId")
    parcel_id: UUID | None = Field(default=None, alias="parcelId")
    interest_type: str | None = Field(default=None, alias="interestType")
    reason: str | None = None
    internal_note: str | None = Field(default=None, alias="internalNote")
    decided_by_subject: str = Field(alias="decidedBySubject")
    decided_at: datetime = Field(alias="decidedAt")
    final_validation: dict[str, Any] | None = Field(default=None, alias="finalValidation")


class StatusHistoryResponse(_Response):
    from_status: str = Field(alias="fromStatus")
    to_status: str = Field(alias="toStatus")
    action: str
    actor_subject: str = Field(alias="actorSubject")
    actor_capability: str = Field(alias="actorCapability")
    reason: str | None = None
    survey_id: UUID | None = Field(default=None, alias="surveyId")
    parcel_id: UUID | None = Field(default=None, alias="parcelId")
    occurred_at: datetime = Field(alias="occurredAt")


class AuditEventResponse(_Response):
    occurred_at: datetime = Field(alias="occurredAt")
    actor_subject: str = Field(alias="actorSubject")
    action: str
    outcome: str
    resource_type: str = Field(alias="resourceType")
    resource_id: UUID | None = Field(default=None, alias="resourceId")
    details: dict[str, Any]


class ApplicationReviewResponse(_Response):
    id: UUID
    reference_no: str = Field(alias="referenceNo")
    status: ReviewStatus
    version: int
    district_code: str | None = Field(default=None, alias="districtCode")
    community_code: str | None = Field(default=None, alias="communityCode")
    applicant: ApplicantSnapshotResponse
    property_description: str | None = Field(default=None, alias="propertyDescription")
    approximate_location: str | None = Field(default=None, alias="approximateLocation")
    proposed_land_use: str | None = Field(default=None, alias="proposedLandUse")
    proposed_tenure_type: str | None = Field(default=None, alias="proposedTenureType")
    acquisition_basis: str | None = Field(default=None, alias="acquisitionBasis")
    neighbour_descriptions: str | None = Field(default=None, alias="neighbourDescriptions")
    supporting_notes: str | None = Field(default=None, alias="supportingNotes")
    provisional_geometry: dict[str, Any] | None = Field(default=None, alias="provisionalGeometry")
    registered_parcel_id: UUID | None = Field(default=None, alias="registeredParcelId")
    registered_parcel_ref: str | None = Field(default=None, alias="registeredParcelRef")
    documents: list[ReviewDocumentResponse]
    surveys: list[ReviewSurveySummaryResponse]
    survey_reviews: list[SurveyReviewRecordResponse] = Field(alias="surveyReviews")
    registration_decision: RegistrationDecisionResponse | None = Field(
        default=None, alias="registrationDecision"
    )
    history: list[StatusHistoryResponse]
    audit_trail: list[AuditEventResponse] = Field(alias="auditTrail")
    allowed_actions: list[str] = Field(alias="allowedActions")
    notice: str = REVIEW_NOTICE


# ---------------------------------------------------------------------------
# Survey review
# ---------------------------------------------------------------------------
class SurveyPhotoMetaResponse(_Response):
    id: UUID
    content_type: str = Field(alias="contentType")
    size_bytes: int = Field(alias="sizeBytes")
    sha256: str
    status: str
    uploaded_at: datetime = Field(alias="uploadedAt")


class NearbyParcelResponse(_Response):
    id: UUID
    parcel_ref: str = Field(alias="parcelRef")
    status: str
    geometry: dict[str, Any]


class SurveyApplicationRefResponse(_Response):
    id: UUID
    reference_no: str = Field(alias="referenceNo")
    status: ReviewStatus
    version: int
    provisional_geometry: dict[str, Any] | None = Field(default=None, alias="provisionalGeometry")


class SurveyQaSummaryResponse(_Response):
    """One technical QA decision as the registry reviewer sees it (PR2-M3)."""

    id: UUID
    survey_capture_version: int = Field(alias="surveyCaptureVersion")
    decision: Literal["APPROVED", "RETURNED"]
    certified: bool
    reason: str | None = None
    reviewed_by_subject: str = Field(alias="reviewedBySubject")
    reviewed_at: datetime = Field(alias="reviewedAt")


class SurveyReviewDetailResponse(_Response):
    id: UUID
    revision: int
    capture_version: int = Field(alias="captureVersion")
    status: str
    survey_purpose: str = Field(alias="surveyPurpose")
    capture_method: str = Field(alias="captureMethod")
    assigned_surveyor_subject: str = Field(alias="assignedSurveyorSubject")
    assigned_by_subject: str = Field(alias="assignedBySubject")
    supersedes_survey_id: UUID | None = Field(default=None, alias="supersedesSurveyId")
    horizontal_accuracy_target_m: float | None = Field(
        default=None, alias="horizontalAccuracyTargetM"
    )
    notes: str | None = None
    assignment_instructions: str | None = Field(default=None, alias="assignmentInstructions")
    submitted_at: datetime | None = Field(default=None, alias="submittedAt")
    draft_geometry: dict[str, Any] | None = Field(default=None, alias="submittedGeometry")
    points: list[SurveyPointResponse]
    photos: list[SurveyPhotoMetaResponse]
    validation: GeometryValidationResponse
    nearby_parcels: list[NearbyParcelResponse] = Field(alias="nearbyParcels")
    application: SurveyApplicationRefResponse
    review: SurveyReviewRecordResponse | None = None
    #: PR2-M3: "QA_APPROVED", "LEGACY_QA_APPROVED" (a later QA approval of a pre-gate
    #: acceptance that failed L-1..L-4), "PR1_PRE_QA" (Accepted under PR1, pre-QA; never a
    #: QA approval) or null; and the technical QA history of this survey.
    qa_basis: Literal["QA_APPROVED", "LEGACY_QA_APPROVED", "PR1_PRE_QA"] | None = Field(
        default=None, alias="qaBasis"
    )
    qa_reviews: list[SurveyQaSummaryResponse] = Field(default_factory=list, alias="qaReviews")
    allowed_actions: list[str] = Field(alias="allowedActions")
    notice: str = (
        "Map rendering is illustrative. The PostGIS validation result is authoritative. "
        + SYNTHETIC_NOTICE
    )


class SurveyDecisionResponse(_Response):
    survey_id: UUID = Field(alias="surveyId")
    survey_status: str = Field(alias="surveyStatus")
    application_id: UUID = Field(alias="applicationId")
    application_status: ReviewStatus = Field(alias="applicationStatus")
    application_version: int = Field(alias="applicationVersion")
    review: SurveyReviewRecordResponse
    replayed: bool
    notice: str = REVIEW_NOTICE


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------
class OwnershipInterestResponse(_Response):
    id: UUID
    party_type: Literal["PERSON", "INSTITUTION"] = Field(alias="partyType")
    party_name: str = Field(alias="partyName")
    interest_type: str = Field(alias="interestType")
    share_numerator: int = Field(alias="shareNumerator")
    share_denominator: int = Field(alias="shareDenominator")
    start_date: date = Field(alias="startDate")
    end_date: date | None = Field(default=None, alias="endDate")
    is_current: bool = Field(alias="isCurrent")
    source_event: str = Field(alias="sourceEvent")
    registration_decision_id: UUID | None = Field(default=None, alias="registrationDecisionId")


class OwnershipHistoryResponse(_Response):
    ownership_interest_id: UUID = Field(alias="ownershipInterestId")
    event_type: str = Field(alias="eventType")
    effective_on: date = Field(alias="effectiveOn")
    recorded_by_subject: str = Field(alias="recordedBySubject")
    recorded_at: datetime = Field(alias="recordedAt")


class RegisteredParcelSummaryResponse(_Response):
    id: UUID
    parcel_ref: str = Field(alias="parcelRef")
    status: str
    area_sqm: float = Field(alias="areaSqm")
    perimeter_m: float = Field(alias="perimeterM")
    measurement_srid: int = Field(alias="measurementSrid")
    registered_at: datetime | None = Field(default=None, alias="registeredAt")
    ledger_status: LedgerStatus = Field(alias="ledgerStatus")
    source_survey_id: UUID | None = Field(default=None, alias="sourceSurveyId")
    registration_application_id: UUID | None = Field(
        default=None, alias="registrationApplicationId"
    )


class RegistrationDecisionResultResponse(_Response):
    application_id: UUID = Field(alias="applicationId")
    application_status: ReviewStatus = Field(alias="applicationStatus")
    application_version: int = Field(alias="applicationVersion")
    decision: RegistrationDecisionResponse
    parcel: RegisteredParcelSummaryResponse | None = None
    ownership: list[OwnershipInterestResponse]
    replayed: bool
    notice: str = REVIEW_NOTICE


class ParcelOwnershipResponse(_Response):
    parcel: RegisteredParcelSummaryResponse
    interests: list[OwnershipInterestResponse]
    history: list[OwnershipHistoryResponse]
    notice: str = (
        "PROTOTYPE — synthetic ownership records with no legal effect. Interest vocabulary "
        "and share rules are placeholders. LEGAL VALIDATION REQUIRED."
    )


class EvidenceDownloadResponse(_Response):
    url: str
    expires_in_seconds: int = Field(alias="expiresInSeconds")
