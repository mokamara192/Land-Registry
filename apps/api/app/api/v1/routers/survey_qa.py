"""PR2-M3 survey QA routes (ADR-0022 C-1, C-3, C-4).

Every route uses the audited permission + jurisdiction guard (`permission_guard`); the
addressed survey's jurisdiction comes from its application (or parcel). The queue is
filtered by scope inside SQL. SoD-2 is enforced by the service and again by PostgreSQL.
QA approval does not accept a survey and never changes registered parcel data.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routers.gis import _report
from app.api.v1.routers.m3_views import evidence_view, legacy_view
from app.authz.guards import permission_guard
from app.core.config import Settings, get_settings
from app.core.security import Principal
from app.db.session import get_session
from app.repositories import survey_qa as qa_repo
from app.repositories.survey_qa import QaReviewRow
from app.schemas.survey_qa import (
    ApproveQaRequest,
    LegacyExceptionListResponse,
    LegacyExceptionResponse,
    LegacyQaDecisionResponse,
    LegacyQaReviewRequest,
    QaCheckResponse,
    QaDecisionResponse,
    QaDetailResponse,
    QaEvidenceResponse,
    QaQueueItemResponse,
    QaQueueResponse,
    QaReviewResponse,
    ReturnQaRequest,
    StartQaRequest,
)
from app.services import survey_qa
from app.services.authorization import Capability

router = APIRouter(prefix="/api/v1/survey-qa", tags=["survey-qa"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]

QA = Capability.SURVEY_QA_REVIEW
QueueReader = Annotated[
    Principal, Depends(permission_guard("SURVEY_QA_QUEUE_VIEWED", "SURVEY_QA", QA))
]
QaReader = Annotated[
    Principal,
    Depends(permission_guard("SURVEY_QA_OPENED", "SURVEY_QA", QA, Capability.SURVEY_QA_RETURN)),
]
QaStarter = Annotated[Principal, Depends(permission_guard("SURVEY_QA_STARTED", "SURVEY_QA", QA))]
QaApprover = Annotated[Principal, Depends(permission_guard("SURVEY_QA_APPROVED", "SURVEY_QA", QA))]
QaReturner = Annotated[
    Principal,
    Depends(permission_guard("SURVEY_QA_RETURNED", "SURVEY_QA", Capability.SURVEY_QA_RETURN)),
]
LegacyReviewer = Annotated[
    Principal, Depends(permission_guard("SURVEY_QA_LEGACY_REVIEWED", "SURVEY_QA", QA))
]

_RESPONSES: dict[int | str, dict[str, str]] = {
    401: {"description": "Not authenticated."},
    403: {"description": "Permission missing, outside jurisdiction, or separation of duties."},
    404: {"description": "No such survey."},
    409: {"description": "Stale version, wrong state or Idempotency-Key reuse."},
    422: {"description": "Missing reason or key, or blocking QA checks failed."},
}


def _review(r: QaReviewRow) -> QaReviewResponse:
    return QaReviewResponse(
        id=r.id,
        surveyCaptureVersion=r.survey_capture_version,
        surveyRevision=r.survey_revision,
        decision=r.decision,  # type: ignore[arg-type]
        certified=r.certified,
        checks=r.checks,
        reviewedGeometrySha256=r.reviewed_geometry_sha256,
        reason=r.reason,
        reviewerComment=r.reviewer_comment,
        successorSurveyId=r.successor_survey_id,
        reviewedBySubject=r.reviewed_by_subject,
        reviewedAt=r.reviewed_at,
    )


def _decision(result: survey_qa.QaDecisionResult) -> QaDecisionResponse:
    return QaDecisionResponse(
        surveyId=result.survey.id,
        surveyStatus=result.survey.status,
        captureVersion=result.survey.capture_version,
        review=_review(result.review) if result.review else None,
        replayed=result.replayed,
    )


@router.get(
    "/queue",
    response_model=QaQueueResponse,
    summary="Surveys awaiting or under technical QA inside your jurisdiction",
    responses=_RESPONSES,
)
async def qa_queue(
    principal: QueueReader,
    session: SessionDependency,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 25,
) -> QaQueueResponse:
    rows, total = await survey_qa.queue(session, principal, page=page, page_size=page_size)
    return QaQueueResponse(
        items=[
            QaQueueItemResponse(
                surveyId=r.survey_id,
                revision=r.revision,
                captureVersion=r.capture_version,
                status=r.status,
                surveyPurpose=r.survey_purpose,
                ownAssignment=r.assigned_surveyor_subject == principal.subject,
                submittedAt=r.submitted_at,
                applicationId=r.application_id,
                applicationReference=r.application_reference,
                parcelId=r.parcel_id,
                districtCode=r.district_code,
            )
            for r in rows
        ],
        page=page,
        pageSize=page_size,
        total=total,
    )


@router.get(
    "/surveys/{survey_id}",
    response_model=QaDetailResponse,
    summary="QA view of a survey: live PostGIS checks, evidence summary, QA history",
    responses=_RESPONSES,
)
async def qa_detail(
    survey_id: UUID,
    principal: QaReader,
    session: SessionDependency,
    settings: SettingsDependency,
) -> QaDetailResponse:
    d = await survey_qa.detail(session, settings, principal, survey_id)
    s = d.survey
    return QaDetailResponse(
        surveyId=s.id,
        revision=s.revision,
        captureVersion=s.capture_version,
        status=s.status,
        surveyPurpose=s.survey_purpose,
        assignedSurveyorSubject=s.assigned_surveyor_subject,
        submittedAt=s.submitted_at,
        submittedGeometry=s.draft_geometry,
        applicationReference=d.application_reference,
        applicationStatus=d.application_status,
        validation=_report(d.validation),
        checks=[
            QaCheckResponse(
                code=c.code,
                status=c.status,  # type: ignore[arg-type]
                detail=c.detail,
                blocking=c.blocking,
            )
            for c in d.checks
        ],
        evidence=QaEvidenceResponse(
            pointCount=d.evidence.point_count,
            pointsWithoutAccuracy=d.evidence.points_without_accuracy,
            maxHorizontalAccuracyM=(
                float(d.evidence.max_horizontal_accuracy_m)
                if d.evidence.max_horizontal_accuracy_m is not None
                else None
            ),
            activePhotos=d.evidence.active_photos,
            toleranceM=float(d.tolerance_m),
        ),
        qaBasis=d.qa_basis,  # type: ignore[arg-type]
        qaBasisLabel=_basis_label(d.qa_basis),
        reviews=[_review(r) for r in d.reviews],
        failedLegacyCriteria=list(d.failed_criteria),
        legacyReviews=[legacy_view(r) for r in d.legacy_reviews],
        resurveyCaseId=d.resurvey_case[0] if d.resurvey_case else None,
        resurveyCaseRef=d.resurvey_case[1] if d.resurvey_case else None,
        fieldEvidence=[evidence_view(e) for e in d.field_evidence],
        allowedActions=survey_qa.allowed_actions(principal, d),
    )


def _basis_label(basis: str | None) -> str | None:
    if basis == "PR1_PRE_QA":
        return survey_qa.PR1_PRE_QA_LABEL
    if basis == "LEGACY_QA_APPROVED":
        return survey_qa.LEGACY_QA_LABEL
    return None


@router.get(
    "/legacy-exceptions",
    response_model=LegacyExceptionListResponse,
    summary="ACCEPTED surveys failing L-1..L-4 (no PR1_PRE_QA) inside your QA jurisdiction",
    responses=_RESPONSES,
)
async def legacy_exceptions(
    principal: QueueReader,
    session: SessionDependency,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 25,
) -> LegacyExceptionListResponse:
    rows, total = await survey_qa.legacy_exceptions(
        session, principal, page=page, page_size=page_size
    )
    return LegacyExceptionListResponse(
        items=[
            LegacyExceptionResponse(
                surveyId=r.survey_id,
                revision=r.revision,
                captureVersion=r.capture_version,
                ownAssignment=r.assigned_surveyor_subject == principal.subject,
                applicationId=r.application_id,
                applicationReference=r.application_reference,
                applicationStatus=r.application_status,
                districtCode=r.district_code,
                failedCriteria=r.failed_criteria,
                registered=r.registered,
                legacyDecision=r.legacy_decision,
                handling=(
                    "Registered: listed for review only; its parcel, geometry and anchor are "
                    "untouched."
                    if r.registered
                    else "Unregistered: registration is refused until a legacy QA approval of "
                    "the current capture version exists."
                ),
            )
            for r in rows
        ],
        page=page,
        pageSize=page_size,
        total=total,
    )


@router.post(
    "/surveys/{survey_id}/legacy-review",
    response_model=LegacyQaDecisionResponse,
    summary="Separate append-only QA of an ACCEPTED survey failing L-1..L-4",
    responses=_RESPONSES,
)
async def legacy_review(
    survey_id: UUID,
    body: LegacyQaReviewRequest,
    principal: LegacyReviewer,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: IdempotencyKey = None,
) -> LegacyQaDecisionResponse:
    result = await survey_qa.legacy_decide(
        session,
        settings,
        principal,
        survey_id,
        decision=body.decision,
        expected_version=body.expected_survey_version,
        reason=body.reason,
        comment=body.comment,
        key=idempotency_key or "",
    )
    async with session.begin():
        basis = await qa_repo.qa_basis(session, survey_id)
    return LegacyQaDecisionResponse(
        surveyId=result.survey.id,
        surveyStatus=result.survey.status,
        qaBasis=basis,
        review=legacy_view(result.review),
        replayed=result.replayed,
    )


@router.post(
    "/surveys/{survey_id}/start",
    response_model=QaDecisionResponse,
    summary="Open the technical QA of a submitted survey",
    responses=_RESPONSES,
)
async def start_qa(
    survey_id: UUID,
    body: StartQaRequest,
    principal: QaStarter,
    session: SessionDependency,
) -> QaDecisionResponse:
    result = await survey_qa.start(
        session, principal, survey_id, expected_version=body.expected_survey_version
    )
    return _decision(result)


@router.post(
    "/surveys/{survey_id}/approve",
    response_model=QaDecisionResponse,
    summary="Approve the technical QA (optionally certified). Does not accept the survey",
    responses=_RESPONSES,
)
async def approve_qa(
    survey_id: UUID,
    body: ApproveQaRequest,
    principal: QaApprover,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: IdempotencyKey = None,
) -> QaDecisionResponse:
    result = await survey_qa.decide(
        session,
        settings,
        principal,
        survey_id,
        decision="APPROVED",
        expected_version=body.expected_survey_version,
        certify=body.certify,
        reason=None,
        comment=body.comment,
        key=idempotency_key or "",
    )
    return _decision(result)


@router.post(
    "/surveys/{survey_id}/return",
    response_model=QaDecisionResponse,
    summary="Return a survey from QA; opens the next revision for the same surveyor",
    responses=_RESPONSES,
)
async def return_qa(
    survey_id: UUID,
    body: ReturnQaRequest,
    principal: QaReturner,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: IdempotencyKey = None,
) -> QaDecisionResponse:
    result = await survey_qa.decide(
        session,
        settings,
        principal,
        survey_id,
        decision="RETURNED",
        expected_version=body.expected_survey_version,
        certify=False,
        reason=body.reason,
        comment=body.comment,
        key=idempotency_key or "",
    )
    return _decision(result)
