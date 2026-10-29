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
    qa_basis: Literal["QA_APPROVED", "PR1_PRE_QA"] | None = Field(default=None, alias="qaBasis")
    qa_basis_label: str | None = Field(default=None, alias="qaBasisLabel")
    reviews: list[QaReviewResponse]
    allowed_actions: list[str] = Field(alias="allowedActions")
    notice: str = QA_NOTICE


class QaDecisionResponse(_Response):
    survey_id: UUID = Field(alias="surveyId")
    survey_status: str = Field(alias="surveyStatus")
    capture_version: int = Field(alias="captureVersion")
    review: QaReviewResponse | None = None
    replayed: bool
    notice: str = QA_NOTICE
