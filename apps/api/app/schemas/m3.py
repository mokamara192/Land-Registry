"""PR2-M3 contracts: resurvey cases, boundary-correction proposals, field evidence, the GIS
workspace and parcel status history.

Requests forbid unknown fields: a client never supplies geometry, hashes, statuses,
reviewers or parcels' jurisdiction; the server derives all of them.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.gis import GeometryValidationResponse
from app.schemas.survey_qa import FieldEvidenceResponse
from app.services.boundary_corrections import PROPOSAL_LABEL, PROPOSAL_NOTICE
from app.services.field_evidence import EVIDENCE_NOTICE
from app.services.gis_workspace import WORKSPACE_NOTICE
from app.services.resurvey import RESURVEY_NOTICE

PARCEL_REF = r"^SL-[A-Z]{2,6}-[0-9]{6}$"


class _Request(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class _Response(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


# ---------------------------------------------------------------------------
# Resurvey cases
# ---------------------------------------------------------------------------
class ResurveyCaseCreateRequest(_Request):
    parcel_ref: str = Field(alias="parcelRef", pattern=PARCEL_REF)
    reason: str = Field(min_length=1, max_length=2000)


class ResurveyAssignRequest(_Request):
    expected_case_version: int = Field(alias="expectedCaseVersion", ge=1)
    assigned_surveyor_subject: str = Field(
        alias="assignedSurveyorSubject", min_length=1, max_length=64
    )
    capture_method: Literal["GNSS_HANDHELD", "GNSS_RTK", "TOTAL_STATION", "DIGITISED"] = Field(
        alias="captureMethod"
    )
    horizontal_accuracy_target_m: float | None = Field(
        default=None, alias="horizontalAccuracyTargetM", gt=0, le=1000
    )
    instructions: str | None = Field(default=None, max_length=2000)


class ResurveyDecisionRequest(_Request):
    expected_case_version: int = Field(alias="expectedCaseVersion", ge=1)
    expected_survey_version: int = Field(alias="expectedSurveyVersion", ge=1)
    reason: str | None = Field(default=None, max_length=2000)
    internal_note: str | None = Field(default=None, alias="internalNote", max_length=2000)


class CloseRequest(_Request):
    expected_version: int = Field(alias="expectedVersion", ge=1)
    reason: str = Field(min_length=1, max_length=2000)


class CaseSummaryResponse(_Response):
    id: UUID
    case_ref: str = Field(alias="caseRef")
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    district_code: str = Field(alias="districtCode")
    status: str
    reason: str
    open_surveys: int = Field(alias="openSurveys")
    created_by_subject: str = Field(alias="createdBySubject")
    created_at: datetime = Field(alias="createdAt")
    closed_at: datetime | None = Field(default=None, alias="closedAt")
    close_reason: str | None = Field(default=None, alias="closeReason")
    version: int


class CaseListResponse(_Response):
    items: list[CaseSummaryResponse]
    page: int
    page_size: int = Field(alias="pageSize")
    total: int
    notice: str = RESURVEY_NOTICE


class CaseCreateResponse(_Response):
    case: CaseSummaryResponse
    replayed: bool
    notice: str = RESURVEY_NOTICE


class CaseSurveyReviewResponse(_Response):
    id: UUID
    decision: str
    survey_capture_version: int = Field(alias="surveyCaptureVersion")
    reason: str | None = None
    successor_survey_id: UUID | None = Field(default=None, alias="successorSurveyId")
    decided_by_subject: str = Field(alias="decidedBySubject")
    decided_at: datetime = Field(alias="decidedAt")


class CaseSurveyResponse(_Response):
    id: UUID
    revision: int
    capture_version: int = Field(alias="captureVersion")
    status: str
    assigned_surveyor_subject: str = Field(alias="assignedSurveyorSubject")
    capture_method: str = Field(alias="captureMethod")
    point_count: int = Field(alias="pointCount")
    submitted_at: datetime | None = Field(default=None, alias="submittedAt")
    submitted_geometry: dict[str, Any] | None = Field(default=None, alias="submittedGeometry")
    qa_basis: str | None = Field(default=None, alias="qaBasis")
    review: CaseSurveyReviewResponse | None = None


class CaseEventResponse(_Response):
    event_type: str = Field(alias="eventType")
    survey_id: UUID | None = Field(default=None, alias="surveyId")
    actor_subject: str = Field(alias="actorSubject")
    detail: str | None = None
    recorded_at: datetime = Field(alias="recordedAt")


class ProposalSummaryResponse(_Response):
    id: UUID
    proposal_ref: str = Field(alias="proposalRef")
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    case_ref: str = Field(alias="caseRef")
    status: str
    label: str = PROPOSAL_LABEL
    applied: Literal[False] = False
    requested_by_subject: str = Field(alias="requestedBySubject")
    requested_at: datetime = Field(alias="requestedAt")
    proposed_geometry_sha256: str = Field(alias="proposedGeometrySha256")


class CaseDetailResponse(_Response):
    case: CaseSummaryResponse
    parcel_status: str = Field(alias="parcelStatus")
    accepted_survey_review_id: UUID | None = Field(default=None, alias="acceptedSurveyReviewId")
    surveys: list[CaseSurveyResponse]
    validation: GeometryValidationResponse | None = None
    events: list[CaseEventResponse]
    evidence: list[FieldEvidenceResponse]
    proposals: list[ProposalSummaryResponse]
    allowed_actions: list[str] = Field(alias="allowedActions")
    notice: str = RESURVEY_NOTICE
    evidence_notice: str = Field(default=EVIDENCE_NOTICE, alias="evidenceNotice")


class CaseDecisionResponse(_Response):
    case: CaseSummaryResponse
    review: CaseSurveyReviewResponse
    replayed: bool
    notice: str = RESURVEY_NOTICE


# ---------------------------------------------------------------------------
# Boundary-correction proposals (never applied in PR2-M3)
# ---------------------------------------------------------------------------
class ProposalCreateRequest(_Request):
    reason: str = Field(min_length=1, max_length=2000)


class ProposalTransitionRequest(_Request):
    expected_version: int = Field(alias="expectedVersion", ge=1)
    reason: str | None = Field(default=None, max_length=2000)


class ProposalNoteRequest(_Request):
    note: str = Field(min_length=1, max_length=2000)


class ProposalEventResponse(_Response):
    event_type: str = Field(alias="eventType")
    actor_subject: str = Field(alias="actorSubject")
    note: str | None = None
    recorded_at: datetime = Field(alias="recordedAt")


class ProposalDetailResponse(_Response):
    id: UUID
    proposal_ref: str = Field(alias="proposalRef")
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    parcel_status: str = Field(alias="parcelStatus")
    district_code: str = Field(alias="districtCode")
    resurvey_case_id: UUID = Field(alias="resurveyCaseId")
    case_ref: str = Field(alias="caseRef")
    source_survey_id: UUID = Field(alias="sourceSurveyId")
    source_survey_revision: int = Field(alias="sourceSurveyRevision")
    source_capture_version: int = Field(alias="sourceCaptureVersion")
    source_qa_review_id: UUID = Field(alias="sourceQaReviewId")
    current_version_no: int = Field(alias="currentVersionNo")
    current_geometry: dict[str, Any] = Field(alias="currentGeometry")
    current_geometry_sha256: str = Field(alias="currentGeometrySha256")
    live_geometry_sha256: str = Field(alias="liveGeometrySha256")
    registered_boundary_unchanged: bool = Field(alias="registeredBoundaryUnchanged")
    proposed_geometry: dict[str, Any] = Field(alias="proposedGeometry")
    proposed_geometry_sha256: str = Field(alias="proposedGeometrySha256")
    geometry_hash_algorithm: str = Field(
        default="SHA-256/EWKB-NDR/SRID4326", alias="geometryHashAlgorithm"
    )
    proposed_area_sqm: float = Field(alias="proposedAreaSqm")
    proposed_perimeter_m: float = Field(alias="proposedPerimeterM")
    current_area_sqm: float = Field(alias="currentAreaSqm")
    current_perimeter_m: float = Field(alias="currentPerimeterM")
    measurement_srid: int = Field(alias="measurementSrid")
    validation_report: dict[str, Any] = Field(alias="validationReport")
    reason: str
    status: str
    label: str = PROPOSAL_LABEL
    applied: Literal[False] = False
    requested_by_subject: str = Field(alias="requestedBySubject")
    requested_at: datetime = Field(alias="requestedAt")
    review_started_by_subject: str | None = Field(default=None, alias="reviewStartedBySubject")
    review_started_at: datetime | None = Field(default=None, alias="reviewStartedAt")
    decided_by_subject: str | None = Field(default=None, alias="decidedBySubject")
    decided_at: datetime | None = Field(default=None, alias="decidedAt")
    decision_reason: str | None = Field(default=None, alias="decisionReason")
    withdrawn_by_subject: str | None = Field(default=None, alias="withdrawnBySubject")
    withdrawn_at: datetime | None = Field(default=None, alias="withdrawnAt")
    withdraw_reason: str | None = Field(default=None, alias="withdrawReason")
    version: int
    events: list[ProposalEventResponse]
    evidence: list[FieldEvidenceResponse]
    allowed_actions: list[str] = Field(alias="allowedActions")
    dependency: str = Field(
        default=(
            "Applying this correction needs PR2-M4 maker-checker and the PR2-M10 "
            "BOUNDARY_VERSIONED ledger event (ADR-0022 C-2); no route applies it in PR2-M3."
        )
    )
    notice: str = PROPOSAL_NOTICE


class ProposalListResponse(_Response):
    items: list[ProposalSummaryResponse]
    page: int
    page_size: int = Field(alias="pageSize")
    total: int
    notice: str = PROPOSAL_NOTICE


class ProposalCreateResponse(_Response):
    proposal: ProposalDetailResponse
    replayed: bool


# ---------------------------------------------------------------------------
# Field evidence
# ---------------------------------------------------------------------------
class EvidenceSupersedeRequest(_Request):
    reason: str = Field(min_length=1, max_length=2000)


class EvidenceRecordedResponse(_Response):
    evidence: FieldEvidenceResponse
    replayed: bool
    notice: str = EVIDENCE_NOTICE


class EvidenceDownloadResponse(_Response):
    url: str
    expires_in_seconds: int = Field(alias="expiresInSeconds")


# ---------------------------------------------------------------------------
# GIS workspace and parcel status history
# ---------------------------------------------------------------------------
class GeometryVersionResponse(_Response):
    version_no: int = Field(alias="versionNo")
    recorded_at: datetime = Field(alias="recordedAt")
    area_sqm: float = Field(alias="areaSqm")
    perimeter_m: float = Field(alias="perimeterM")
    measurement_srid: int = Field(alias="measurementSrid")
    source_survey_id: UUID | None = Field(default=None, alias="sourceSurveyId")
    geometry_sha256: str = Field(alias="geometrySha256")
    geometry: dict[str, Any]


class StatusHistoryResponse(_Response):
    from_status: str | None = Field(default=None, alias="fromStatus")
    to_status: str = Field(alias="toStatus")
    effective_at: datetime | None = Field(default=None, alias="effectiveAt")
    recorded_at: datetime = Field(alias="recordedAt")
    actor_subject: str = Field(alias="actorSubject")
    origin: str
    note: str | None = None


class StatusHistoryListResponse(_Response):
    parcel_id: UUID = Field(alias="parcelId")
    items: list[StatusHistoryResponse]
    notice: str = (
        "Append-only status history written by the database. PR2-M3 never changes the "
        "status of a REGISTERED parcel (ADR-0022 C-5)."
    )


class NearbyParcelResponse(_Response):
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    status: str
    relationship: Literal["TOUCHING", "OVERLAP", "NEARBY"]
    geometry: dict[str, Any]


class OverlayResponse(_Response):
    available: bool
    label: str
    active: bool | None = None
    active_restrictions: int | None = Field(default=None, alias="activeRestrictions")
    enforced: Literal[False] | None = None


class WorkspaceResponse(_Response):
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    district_code: str = Field(alias="districtCode")
    status: str
    ledger_status: str = Field(alias="ledgerStatus")
    geometry: dict[str, Any]
    area_sqm: float = Field(alias="areaSqm")
    perimeter_m: float = Field(alias="perimeterM")
    measurement_srid: int = Field(alias="measurementSrid")
    live_geometry_sha256: str = Field(alias="liveGeometrySha256")
    geometry_hash_algorithm: str = Field(
        default="SHA-256/EWKB-NDR/SRID4326", alias="geometryHashAlgorithm"
    )
    boundary_history: list[GeometryVersionResponse] = Field(alias="boundaryHistory")
    status_history: list[StatusHistoryResponse] = Field(alias="statusHistory")
    nearby: list[NearbyParcelResponse]
    overlaps: list[str]
    restricted_overlay: OverlayResponse | None = Field(default=None, alias="restrictedOverlay")
    disputed_overlay: OverlayResponse = Field(alias="disputedOverlay")
    resurvey_cases: list[CaseSummaryResponse] = Field(alias="resurveyCases")
    proposals: list[ProposalSummaryResponse]
    export_allowed: bool = Field(alias="exportAllowed")
    notice: str = WORKSPACE_NOTICE
