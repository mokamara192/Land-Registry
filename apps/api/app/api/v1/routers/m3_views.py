"""Response mapping shared by the PR2-M3 routers (no business rules)."""

from __future__ import annotations

from app.repositories import boundary as boundary_repo
from app.repositories import field_evidence as evidence_repo
from app.repositories import resurvey as resurvey_repo
from app.repositories import review as review_repo
from app.repositories import survey_qa as qa_repo
from app.schemas.m3 import (
    CaseSummaryResponse,
    CaseSurveyReviewResponse,
    ProposalDetailResponse,
    ProposalEventResponse,
    ProposalSummaryResponse,
)
from app.schemas.survey_qa import FieldEvidenceResponse, LegacyQaReviewResponse


def evidence_view(e: evidence_repo.EvidenceItem) -> FieldEvidenceResponse:
    return FieldEvidenceResponse(
        id=e.id,
        parentKind=e.parent_kind,
        parentId=e.parent_id,
        surveyRevision=e.survey_revision,
        surveyCaptureVersion=e.survey_capture_version,
        kind=e.kind,
        description=e.description,
        partyRole=e.party_role,
        acknowledgement=e.acknowledgement,
        location=e.location,
        hasFile=e.has_file,
        contentType=e.content_type,
        sizeBytes=e.size_bytes,
        sha256=e.sha256,
        status=e.status,
        staleReason=e.stale_reason,
        supersedeReason=e.supersede_reason,
        supersededAt=e.superseded_at,
        recordedBySubject=e.recorded_by_subject,
        recordedAt=e.recorded_at,
    )


def legacy_view(r: qa_repo.LegacyQaReviewRow) -> LegacyQaReviewResponse:
    return LegacyQaReviewResponse(
        id=r.id,
        surveyCaptureVersion=r.survey_capture_version,
        surveyRevision=r.survey_revision,
        decision=r.decision,  # type: ignore[arg-type]
        failedCriteria=r.failed_criteria,
        checks=r.checks,
        reviewedGeometrySha256=r.reviewed_geometry_sha256,
        reason=r.reason,
        reviewerComment=r.reviewer_comment,
        reviewedBySubject=r.reviewed_by_subject,
        reviewedAt=r.reviewed_at,
    )


def case_view(c: resurvey_repo.CaseRow) -> CaseSummaryResponse:
    return CaseSummaryResponse(
        id=c.id,
        caseRef=c.case_ref,
        parcelId=c.parcel_id,
        parcelRef=c.parcel_ref,
        districtCode=c.district_code,
        status=c.status,
        reason=c.reason,
        openSurveys=c.open_surveys,
        createdBySubject=c.created_by_subject,
        createdAt=c.created_at,
        closedAt=c.closed_at,
        closeReason=c.close_reason,
        version=c.version,
    )


def case_review_view(r: review_repo.SurveyReviewRow) -> CaseSurveyReviewResponse:
    return CaseSurveyReviewResponse(
        id=r.id,
        decision=r.decision,
        surveyCaptureVersion=r.survey_capture_version,
        reason=r.reason,
        successorSurveyId=r.successor_survey_id,
        decidedBySubject=r.decided_by_subject,
        decidedAt=r.decided_at,
    )


def proposal_summary(p: boundary_repo.ProposalRow) -> ProposalSummaryResponse:
    return ProposalSummaryResponse(
        id=p.id,
        proposalRef=p.proposal_ref,
        parcelId=p.parcel_id,
        parcelRef=p.parcel_ref,
        caseRef=p.case_ref,
        status=p.status,
        requestedBySubject=p.requested_by_subject,
        requestedAt=p.requested_at,
        proposedGeometrySha256=p.proposed_geometry_sha256,
    )


def proposal_view(
    p: boundary_repo.ProposalRow,
    events: list[boundary_repo.ProposalEventRow],
    evidence: list[evidence_repo.EvidenceItem],
    actions: list[str],
) -> ProposalDetailResponse:
    return ProposalDetailResponse(
        id=p.id,
        proposalRef=p.proposal_ref,
        parcelId=p.parcel_id,
        parcelRef=p.parcel_ref,
        parcelStatus=p.parcel_status,
        districtCode=p.district_code,
        resurveyCaseId=p.resurvey_case_id,
        caseRef=p.case_ref,
        sourceSurveyId=p.source_survey_id,
        sourceSurveyRevision=p.source_survey_revision,
        sourceCaptureVersion=p.source_capture_version,
        sourceQaReviewId=p.source_qa_review_id,
        currentVersionNo=p.current_version_no,
        currentGeometry=p.current_geometry,
        currentGeometrySha256=p.current_geometry_sha256,
        liveGeometrySha256=p.live_geometry_sha256,
        registeredBoundaryUnchanged=p.live_geometry_sha256 == p.current_geometry_sha256,
        proposedGeometry=p.proposed_geometry,
        proposedGeometrySha256=p.proposed_geometry_sha256,
        proposedAreaSqm=float(p.proposed_area_sqm),
        proposedPerimeterM=float(p.proposed_perimeter_m),
        currentAreaSqm=float(p.current_area_sqm),
        currentPerimeterM=float(p.current_perimeter_m),
        measurementSrid=p.measurement_srid,
        validationReport=p.validation_report,
        reason=p.reason,
        status=p.status,
        requestedBySubject=p.requested_by_subject,
        requestedAt=p.requested_at,
        reviewStartedBySubject=p.review_started_by_subject,
        reviewStartedAt=p.review_started_at,
        decidedBySubject=p.decided_by_subject,
        decidedAt=p.decided_at,
        decisionReason=p.decision_reason,
        withdrawnBySubject=p.withdrawn_by_subject,
        withdrawnAt=p.withdrawn_at,
        withdrawReason=p.withdraw_reason,
        version=p.version,
        events=[
            ProposalEventResponse(
                eventType=e.event_type,
                actorSubject=e.actor_subject,
                note=e.note,
                recordedAt=e.recorded_at,
            )
            for e in events
        ],
        evidence=[evidence_view(e) for e in evidence],
        allowedActions=actions,
    )
