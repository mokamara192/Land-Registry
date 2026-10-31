"""PR2-M3 survey QA contracts (ADR-0022 C-3, C-4).

Requests forbid unknown fields: a client cannot supply geometry, checks, a reviewer or a
status; the server decides all of them.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.gis import GeometryValidationResponse
from app.services.survey_qa import QA_NOTICE


class _Request(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class _Response(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class StartQaRequest(_Request):
    expected_survey_version: int = Field(alias="expectedSurveyVersion", ge=1)


class ApproveQaRequest(_Request):
    expected_survey_version: int = Field(alias="expectedSurveyVersion", ge=1)
    certify: bool = Field(
        default=False, description="Record the approval as certified (needs survey:certify)."
    )
    comment: str | None = Field(default=None, max_length=2000)


class ReturnQaRequest(_Request):
    expected_survey_version: int = Field(alias="expectedSurveyVersion", ge=1)
    reason: str = Field(min_length=1, max_length=2000, description="Shared with the surveyor.")
    comment: str | None = Field(default=None, max_length=2000)


class QaCheckResponse(_Response):
    code: str
    status: Literal["PASS", "WARN", "FAIL"]
    detail: str
    blocking: bool


class QaReviewResponse(_Response):
    id: UUID
    survey_capture_version: int = Field(alias="surveyCaptureVersion")
    survey_revision: int = Field(alias="surveyRevision")
    decision: Literal["APPROVED", "RETURNED"]
    certified: bool
    checks: dict[str, Any]
    reviewed_geometry_sha256: str = Field(alias="reviewedGeometrySha256")
    reason: str | None = None
    reviewer_comment: str | None = Field(default=None, alias="reviewerComment")
    successor_survey_id: UUID | None = Field(default=None, alias="successorSurveyId")
    reviewed_by_subject: str = Field(alias="reviewedBySubject")
    reviewed_at: datetime = Field(alias="reviewedAt")


class QaQueueItemResponse(_Response):
    survey_id: UUID = Field(alias="surveyId")
    revision: int
    capture_version: int = Field(alias="captureVersion")
    status: str
    survey_purpose: str = Field(alias="surveyPurpose")
    own_assignment: bool = Field(
        alias="ownAssignment", description="You captured this survey and cannot QA it."
    )
    submitted_at: datetime | None = Field(default=None, alias="submittedAt")
    application_id: UUID | None = Field(default=None, alias="applicationId")
    application_reference: str | None = Field(default=None, alias="applicationReference")
    parcel_id: UUID | None = Field(default=None, alias="parcelId")
    district_code: str | None = Field(default=None, alias="districtCode")


class QaQueueResponse(_Response):
    items: list[QaQueueItemResponse]
    page: int
    page_size: int = Field(alias="pageSize")
    total: int
    notice: str = QA_NOTICE


class QaEvidenceResponse(_Response):
    point_count: int = Field(alias="pointCount")
    points_without_accuracy: int = Field(alias="pointsWithoutAccuracy")
    max_horizontal_accuracy_m: float | None = Field(alias="maxHorizontalAccuracyM")
    active_photos: int = Field(alias="activePhotos")
    tolerance_m: float = Field(alias="toleranceM")


class LegacyQaReviewRequest(_Request):
    expected_survey_version: int = Field(alias="expectedSurveyVersion", ge=1)
    decision: Literal["APPROVED", "NOT_APPROVED"]
    reason: str | None = Field(default=None, max_length=2000)
    comment: str | None = Field(default=None, max_length=2000)


class LegacyQaReviewResponse(_Response):
    id: UUID
    survey_capture_version: int = Field(alias="surveyCaptureVersion")
    survey_revision: int = Field(alias="surveyRevision")
    decision: Literal["APPROVED", "NOT_APPROVED"]
    failed_criteria: list[str] = Field(alias="failedCriteria")
    checks: dict[str, Any]
    reviewed_geometry_sha256: str = Field(alias="reviewedGeometrySha256")
    reason: str | None = None
    reviewer_comment: str | None = Field(default=None, alias="reviewerComment")
    reviewed_by_subject: str = Field(alias="reviewedBySubject")
    reviewed_at: datetime = Field(alias="reviewedAt")


class LegacyQaDecisionResponse(_Response):
    survey_id: UUID = Field(alias="surveyId")
    survey_status: str = Field(alias="surveyStatus")
    qa_basis: str | None = Field(default=None, alias="qaBasis")
    review: LegacyQaReviewResponse
    replayed: bool
    notice: str = QA_NOTICE


class LegacyExceptionResponse(_Response):
    survey_id: UUID = Field(alias="surveyId")
    revision: int
    capture_version: int = Field(alias="captureVersion")
    own_assignment: bool = Field(alias="ownAssignment")
    application_id: UUID | None = Field(default=None, alias="applicationId")
    application_reference: str | None = Field(default=None, alias="applicationReference")
    application_status: str | None = Field(default=None, alias="applicationStatus")
    district_code: str | None = Field(default=None, alias="districtCode")
    failed_criteria: list[str] = Field(alias="failedCriteria")
    registered: bool
    legacy_decision: str | None = Field(default=None, alias="legacyDecision")
    handling: str


class LegacyExceptionListResponse(_Response):
    items: list[LegacyExceptionResponse]
    page: int
    page_size: int = Field(alias="pageSize")
    total: int
    notice: str = QA_NOTICE


class FieldEvidenceResponse(_Response):
    id: UUID
    parent_kind: str = Field(alias="parentKind")
    parent_id: UUID = Field(alias="parentId")
    survey_revision: int | None = Field(default=None, alias="surveyRevision")
    survey_capture_version: int | None = Field(default=None, alias="surveyCaptureVersion")
    kind: str
    description: str
    party_role: str | None = Field(default=None, alias="partyRole")
    acknowledgement: str | None = None
    location: dict[str, Any] | None = None
    has_file: bool = Field(alias="hasFile")
    content_type: str | None = Field(default=None, alias="contentType")
    size_bytes: int | None = Field(default=None, alias="sizeBytes")
    sha256: str | None = None
    status: str
    stale_reason: str | None = Field(default=None, alias="staleReason")
    supersede_reason: str | None = Field(default=None, alias="supersedeReason")
    superseded_at: datetime | None = Field(default=None, alias="supersededAt")
    recorded_by_subject: str = Field(alias="recordedBySubject")
    recorded_at: datetime = Field(alias="recordedAt")


class QaDetailResponse(_Response):
    survey_id: UUID = Field(alias="surveyId")
    revision: int
    capture_version: int = Field(alias="captureVersion")
    status: str
    survey_purpose: str = Field(alias="surveyPurpose")
    assigned_surveyor_subject: str = Field(alias="assignedSurveyorSubject")
    submitted_at: datetime | None = Field(default=None, alias="submittedAt")
    submitted_geometry: dict[str, Any] | None = Field(default=None, alias="submittedGeometry")
    application_reference: str | None = Field(default=None, alias="applicationReference")
    application_status: str | None = Field(default=None, alias="applicationStatus")
    validation: GeometryValidationResponse
    checks: list[QaCheckResponse]
    evidence: QaEvidenceResponse
    qa_basis: Literal["QA_APPROVED", "LEGACY_QA_APPROVED", "PR1_PRE_QA"] | None = Field(
        default=None, alias="qaBasis"
    )
    qa_basis_label: str | None = Field(default=None, alias="qaBasisLabel")
    reviews: list[QaReviewResponse]
    #: PR2-M3 legacy exception (ACCEPTED survey failing L-1..L-4); empty otherwise.
    failed_legacy_criteria: list[str] = Field(default_factory=list, alias="failedLegacyCriteria")
    legacy_reviews: list[LegacyQaReviewResponse] = Field(
        default_factory=list, alias="legacyReviews"
    )
    resurvey_case_id: UUID | None = Field(default=None, alias="resurveyCaseId")
    resurvey_case_ref: str | None = Field(default=None, alias="resurveyCaseRef")
    field_evidence: list[FieldEvidenceResponse] = Field(default_factory=list, alias="fieldEvidence")
    allowed_actions: list[str] = Field(alias="allowedActions")
    notice: str = QA_NOTICE


class QaDecisionResponse(_Response):
    survey_id: UUID = Field(alias="surveyId")
    survey_status: str = Field(alias="surveyStatus")
    capture_version: int = Field(alias="captureVersion")
    review: QaReviewResponse | None = None
    replayed: bool
    notice: str = QA_NOTICE
