"""PR1-M6 officer review, survey decision and registration routes.

Every route declares a capability guard derived server-side from verified token
roles; a denial is written to `audit_events` before the 403 is returned. All
decisions require optimistic-concurrency versions and an Idempotency-Key. The
browser is never trusted for state, geometry, measurements or ownership.

No Fabric (M7), certificate/QR (M8) or transfer (M9) endpoint exists here.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routers.gis import _report
from app.api.v1.routers.surveys import _point
from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.security import AuthorizationError, CurrentPrincipal, Principal
from app.db.session import get_session
from app.repositories import applications as app_repo
from app.repositories import audit as audit_repo
from app.repositories import cadastre as cadastre_repo
from app.repositories import review as review_repo
from app.schemas.review import (
    ApplicantSnapshotResponse,
    ApplicationReviewResponse,
    ApproveRegistrationRequest,
    AuditEventResponse,
    EvidenceDownloadResponse,
    NearbyParcelResponse,
    OwnershipHistoryResponse,
    OwnershipInterestResponse,
    ParcelOwnershipResponse,
    QueueItemResponse,
    QueueResponse,
    RegisteredParcelSummaryResponse,
    RegistrationDecisionResponse,
    RegistrationDecisionResultResponse,
    RejectRegistrationRequest,
    ReviewDocumentResponse,
    ReviewStatus,
    ReviewSurveySummaryResponse,
    StartReviewRequest,
    StatusHistoryResponse,
    SurveyApplicationRefResponse,
    SurveyDecisionRequest,
    SurveyDecisionResponse,
    SurveyPhotoMetaResponse,
    SurveyReviewDetailResponse,
    SurveyReviewRecordResponse,
)
from app.services import audit, review
from app.services.authorization import Capability, capabilities_for
from app.services.workflow import (
    REGISTRATION_REJECTABLE_STATUSES,
    REVIEW_QUEUE_STATUSES,
    SURVEY_ASSIGNABLE_STATUSES,
    SURVEY_DECISION_STATUSES,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1", tags=["officer-review"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]

APPROVAL_CAPABILITIES = (
    Capability.APPLICATION_APPROVE,
    Capability.PARCEL_REGISTER,
    Capability.OWNERSHIP_REGISTER,
)


def _path_resource_id(request: Request) -> UUID | None:
    for value in request.path_params.values():
        try:
            return UUID(str(value))
        except ValueError:
            continue
    return None


def officer_capability(
    action: str, resource_type: str, *required: Capability, all_of: bool = False
) -> Any:
    """Capability guard that records every denial in the audit trail."""
    allowed = frozenset(c.value for c in required)

    async def _guard(
        request: Request, principal: CurrentPrincipal, session: SessionDependency
    ) -> Principal:
        held = {c.value for c in capabilities_for(principal.roles)}
        permitted = allowed <= held if all_of else not held.isdisjoint(allowed)
        if not permitted:
            logger.warning(
                "authorization_denied",
                path=request.url.path,
                method=request.method,
                subject=principal.subject,
                required_capabilities=sorted(allowed),
            )
            resource_id = _path_resource_id(request)
            await audit.record_outside(
                session,
                principal,
                action,
                "DENIED",
                resource_type,
                resource_id,
                # No FK: a guessed id is recorded as-is, never resolved or echoed.
                resource_id if resource_type == "APPLICATION" else None,
                {"requiredCapabilities": sorted(allowed), "method": request.method},
            )
            raise AuthorizationError(
                "Your role does not permit this action.",
                details={"requiredCapabilities": sorted(allowed)},
            )
        return principal

    return _guard


QueueReader = Annotated[
    Principal,
    Depends(
        officer_capability("REVIEW_QUEUE_VIEWED", "REVIEW_QUEUE", Capability.APPLICATION_REVIEW)
    ),
]
ApplicationReviewer = Annotated[
    Principal,
    Depends(officer_capability("REVIEW_OPENED", "APPLICATION", Capability.APPLICATION_REVIEW)),
]
ReviewStarter = Annotated[
    Principal,
    Depends(officer_capability("REVIEW_STARTED", "APPLICATION", Capability.APPLICATION_REVIEW)),
]
DocumentReviewer = Annotated[
    Principal,
    Depends(
        officer_capability("DOCUMENT_ACCESS_GRANTED", "DOCUMENT", Capability.APPLICATION_REVIEW)
    ),
]
SurveyReviewer = Annotated[
    Principal,
    Depends(officer_capability("SURVEY_REVIEW_OPENED", "SURVEY", Capability.SURVEY_REVIEW)),
]
PhotoReviewer = Annotated[
    Principal,
    Depends(
        officer_capability("SURVEY_PHOTO_ACCESS_GRANTED", "SURVEY_PHOTO", Capability.SURVEY_REVIEW)
    ),
]
SurveyAcceptor = Annotated[
    Principal,
    Depends(officer_capability("SURVEY_ACCEPTED", "SURVEY", Capability.SURVEY_REVIEW)),
]
SurveyCorrector = Annotated[
    Principal,
    Depends(officer_capability("SURVEY_CORRECTION_REQUESTED", "SURVEY", Capability.SURVEY_REVIEW)),
]
SurveyRejecter = Annotated[
    Principal,
    Depends(officer_capability("SURVEY_REJECTED", "SURVEY", Capability.SURVEY_REVIEW)),
]
RegistrationApprover = Annotated[
    Principal,
    Depends(
        officer_capability(
            "REGISTRATION_APPROVED", "APPLICATION", *APPROVAL_CAPABILITIES, all_of=True
        )
    ),
]
RegistrationRejecter = Annotated[
    Principal,
    Depends(
        officer_capability("REGISTRATION_REJECTED", "APPLICATION", Capability.APPLICATION_REJECT)
    ),
]
OwnershipReader = Annotated[
    Principal,
    Depends(
        officer_capability(
            "OWNERSHIP_VIEWED",
            "OWNERSHIP",
            Capability.OWNERSHIP_REGISTER,
            Capability.RECORD_VIEW_NATIONAL,
        )
    ),
]

_AUTH_RESPONSES: dict[int | str, dict[str, str]] = {
    401: {"description": "Not authenticated."},
    403: {"description": "Capability missing, or separation-of-duties refusal."},
    404: {"description": "No such submitted case or resource."},
}
_DECISION_RESPONSES: dict[int | str, dict[str, str]] = {
    **_AUTH_RESPONSES,
    409: {"description": "Stale version, invalid state, already decided or parcel conflict."},
    422: {"description": "Missing reason, key or precondition."},
}


# ---------------------------------------------------------------------------
# Mapping
# ---------------------------------------------------------------------------
def _f(value: Decimal | float | None) -> float | None:
    return float(value) if value is not None else None


def _held(principal: Principal) -> set[str]:
    return {c.value for c in capabilities_for(principal.roles)}


def _application_actions(principal: Principal, status: str) -> list[str]:
    held = _held(principal)
    actions: list[str] = []
    if status == "SUBMITTED" and Capability.APPLICATION_REVIEW.value in held:
        actions.append("START_REVIEW")
    if status in SURVEY_ASSIGNABLE_STATUSES and Capability.SURVEY_ASSIGN.value in held:
        actions.append("ASSIGN_SURVEY")
    if status == "SURVEY_ACCEPTED" and {c.value for c in APPROVAL_CAPABILITIES} <= held:
        actions.append("APPROVE_REGISTRATION")
    if status in REGISTRATION_REJECTABLE_STATUSES and Capability.APPLICATION_REJECT.value in held:
        actions.append("REJECT_REGISTRATION")
    return actions


def _survey_actions(
    principal: Principal, survey_status: str, application_status: str, surveyor_subject: str
) -> list[str]:
    if (
        survey_status == "SUBMITTED_FOR_REVIEW"
        and application_status in SURVEY_DECISION_STATUSES
        and Capability.SURVEY_REVIEW.value in _held(principal)
        and principal.subject != surveyor_subject
    ):
        return ["ACCEPT_SURVEY", "REQUEST_CORRECTION", "REJECT_SURVEY"]
    return []


def _survey_review_record(r: review_repo.SurveyReviewRow) -> SurveyReviewRecordResponse:
    return SurveyReviewRecordResponse(
        id=r.id,
        surveyId=r.survey_id,
        decision=r.decision,  # type: ignore[arg-type]
        surveyRevision=r.survey_revision,
        surveyCaptureVersion=r.survey_capture_version,
        areaSqm=_f(r.area_sqm),
        perimeterM=_f(r.perimeter_m),
        measurementSrid=r.measurement_srid,
        acceptedGeometry=r.accepted_geometry,
        reason=r.reason,
        internalNote=r.internal_note,
        successorSurveyId=r.successor_survey_id,
        decidedBySubject=r.decided_by_subject,
        decidedAt=r.decided_at,
    )


def _decision(d: review_repo.RegistrationDecisionRow) -> RegistrationDecisionResponse:
    return RegistrationDecisionResponse(
        id=d.id,
        decision=d.decision,  # type: ignore[arg-type]
        surveyId=d.survey_id,
        parcelId=d.parcel_id,
        interestType=d.interest_type,
        reason=d.reason,
        internalNote=d.internal_note,
        decidedBySubject=d.decided_by_subject,
        decidedAt=d.decided_at,
        finalValidation=d.final_validation_report,
    )


def _survey_summary(s: review_repo.ReviewSurveyRow) -> ReviewSurveySummaryResponse:
    return ReviewSurveySummaryResponse(
        id=s.id,
        revision=s.revision,
        captureVersion=s.capture_version,
        status=s.status,
        surveyPurpose=s.survey_purpose,
        captureMethod=s.capture_method,
        assignedSurveyorSubject=s.assigned_surveyor_subject,
        supersedesSurveyId=s.supersedes_survey_id,
        pointCount=s.point_count,
        photoCount=s.photo_count,
        submittedAt=s.submitted_at,
        createdAt=s.created_at,
    )


def _parcel_summary(p: cadastre_repo.ParcelRow) -> RegisteredParcelSummaryResponse:
    return RegisteredParcelSummaryResponse(
        id=p.id,
        parcelRef=p.parcel_ref,
        status=p.status,
        areaSqm=float(p.area_sqm),
        perimeterM=float(p.perimeter_m),
        measurementSrid=p.measurement_srid,
        registeredAt=p.registered_at,
        ledgerStatus=p.ledger_status,  # type: ignore[arg-type]
        sourceSurveyId=p.source_survey_id,
        registrationApplicationId=p.registration_application_id,
    )


def _interest(i: review_repo.InterestRow) -> OwnershipInterestResponse:
    return OwnershipInterestResponse(
        id=i.id,
        partyType=i.party_type,  # type: ignore[arg-type]
        partyName=i.party_name,
        interestType=i.interest_type,
        shareNumerator=i.share_numerator,
        shareDenominator=i.share_denominator,
        startDate=i.start_date,
        endDate=i.end_date,
        isCurrent=i.is_current,
        sourceEvent=i.source_event,
        registrationDecisionId=i.registration_decision_id,
    )


def _audit(a: audit_repo.AuditRow) -> AuditEventResponse:
    return AuditEventResponse(
        occurredAt=a.occurred_at,
        actorSubject=a.actor_subject,
        action=a.action,
        outcome=a.outcome,
        resourceType=a.resource_type,
        resourceId=a.resource_id,
        details=a.details,
    )


def _status(value: str) -> ReviewStatus:
    return value  # type: ignore[return-value]


def _registration_result(
    result: review.RegistrationResult,
) -> RegistrationDecisionResultResponse:
    return RegistrationDecisionResultResponse(
        applicationId=result.application.id,
        applicationStatus=_status(result.application.status),
        applicationVersion=result.application.version,
        decision=_decision(result.decision),
        parcel=_parcel_summary(result.parcel) if result.parcel else None,
        ownership=[_interest(i) for i in result.interests],
        replayed=result.replayed,
    )


def _snapshot(a: app_repo.ApplicationRow) -> ApplicantSnapshotResponse:
    return ApplicantSnapshotResponse(
        name=a.submitted_applicant_name,
        contactEmail=a.submitted_contact_email,
        contactPhone=a.submitted_contact_phone,
        submittedAt=a.submitted_at,
    )


# ---------------------------------------------------------------------------
# Queue and application review
# ---------------------------------------------------------------------------
@router.get(
    "/officer/review-queue",
    response_model=QueueResponse,
    summary="Paginated, filterable queue of submitted cases",
    responses=_AUTH_RESPONSES,
)
async def review_queue(
    _principal: QueueReader,
    session: SessionDependency,
    status: Annotated[list[ReviewStatus] | None, Query()] = None,
    district_code: Annotated[
        str | None, Query(alias="districtCode", pattern=r"^[A-Z]{2,6}$")
    ] = None,
    community_code: Annotated[
        str | None, Query(alias="communityCode", pattern=r"^[A-Z0-9-]{1,40}$")
    ] = None,
    reference: Annotated[str | None, Query(pattern=r"^[A-Z0-9-]{1,15}$")] = None,
    sort: Annotated[Literal["submittedAt", "updatedAt"], Query()] = "submittedAt",
    order: Annotated[Literal["asc", "desc"], Query()] = "desc",
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 25,
) -> QueueResponse:
    rows, total = await review.review_queue(
        session,
        statuses=list(status) if status else list(REVIEW_QUEUE_STATUSES),
        district_code=district_code,
        community_code=community_code,
        reference_prefix=reference,
        sort=sort,
        descending=order == "desc",
        page=page,
        page_size=page_size,
    )
    return QueueResponse(
        items=[
            QueueItemResponse(
                id=r.id,
                referenceNo=r.reference_no,
                status=_status(r.status),
                version=r.version,
                districtCode=r.district_code,
                communityCode=r.community_code,
                submittedAt=r.submitted_at,
                updatedAt=r.updated_at,
                surveyCount=r.survey_count,
                latestSurveyId=r.latest_survey_id,
                latestSurveyStatus=r.latest_survey_status,
            )
            for r in rows
        ],
        page=page,
        pageSize=page_size,
        total=total,
    )


@router.get(
    "/officer/applications/{application_id}",
    response_model=ApplicationReviewResponse,
    summary="Review a submitted application with its surveys, decisions and history",
    responses=_AUTH_RESPONSES,
)
async def application_review(
    application_id: UUID, principal: ApplicationReviewer, session: SessionDependency
) -> ApplicationReviewResponse:
    data = await review.get_application_review(session, principal, application_id)
    a = data.application
    return ApplicationReviewResponse(
        id=a.id,
        referenceNo=a.reference_no,
        status=_status(a.status),
        version=a.version,
        districtCode=a.district_code,
        communityCode=a.community_code,
        applicant=_snapshot(a),
        propertyDescription=a.property_description,
        approximateLocation=a.approximate_location,
        proposedLandUse=a.proposed_land_use,
        proposedTenureType=a.proposed_tenure_type,
        acquisitionBasis=a.acquisition_basis,
        neighbourDescriptions=a.neighbour_descriptions,
        supportingNotes=a.supporting_notes,
        provisionalGeometry=a.provisional_geometry,
        registeredParcelId=a.registered_parcel_id,
        registeredParcelRef=a.registered_parcel_ref,
        documents=[
            ReviewDocumentResponse(
                id=d.id,
                documentType=d.document_type,
                versionNo=d.version_no,
                originalFilename=d.original_filename,
                contentType=d.content_type,
                sizeBytes=d.size_bytes,
                sha256=d.sha256,
                status=d.status,
                uploadedAt=d.uploaded_at,
            )
            for d in data.documents
        ],
        surveys=[_survey_summary(s) for s in data.surveys],
        surveyReviews=[_survey_review_record(r) for r in data.survey_reviews],
        registrationDecision=_decision(data.decision) if data.decision else None,
        history=[
            StatusHistoryResponse(
                fromStatus=h.from_status,
                toStatus=h.to_status,
                action=h.action,
                actorSubject=h.actor_subject,
                actorCapability=h.actor_capability,
                reason=h.reason,
                surveyId=h.survey_id,
                parcelId=h.parcel_id,
                occurredAt=h.occurred_at,
            )
            for h in data.history
        ],
        auditTrail=[_audit(e) for e in data.audit_trail],
        allowedActions=_application_actions(principal, a.status),
    )


@router.post(
    "/officer/applications/{application_id}/start-review",
    response_model=ApplicationReviewResponse,
    summary="Move a SUBMITTED case to UNDER_REVIEW",
    responses=_DECISION_RESPONSES,
)
async def start_review(
    application_id: UUID,
    body: StartReviewRequest,
    principal: ReviewStarter,
    session: SessionDependency,
) -> ApplicationReviewResponse:
    await review.start_review(session, principal, application_id, body.expected_version)
    return await application_review(application_id, principal, session)


@router.get(
    "/officer/applications/{application_id}/documents/{document_id}/download",
    response_model=EvidenceDownloadResponse,
    summary="Short-lived private download grant for a submitted document",
    responses=_AUTH_RESPONSES,
)
async def document_download(
    application_id: UUID,
    document_id: UUID,
    principal: DocumentReviewer,
    session: SessionDependency,
    settings: SettingsDependency,
) -> EvidenceDownloadResponse:
    url = await review.document_download_url(session, principal, application_id, document_id)
    return EvidenceDownloadResponse(url=url, expiresInSeconds=settings.s3_presign_expiry_seconds)


# ---------------------------------------------------------------------------
# Survey review and decisions
# ---------------------------------------------------------------------------
@router.get(
    "/officer/surveys/{survey_id}",
    response_model=SurveyReviewDetailResponse,
    summary="Review a survey: points, accuracy, photos, live PostGIS validation and map context",
    responses=_AUTH_RESPONSES,
)
async def survey_review(
    survey_id: UUID,
    principal: SurveyReviewer,
    session: SessionDependency,
    settings: SettingsDependency,
) -> SurveyReviewDetailResponse:
    data = await review.get_survey_review(session, settings, principal, survey_id)
    s = data.survey
    return SurveyReviewDetailResponse(
        id=s.id,
        revision=s.revision,
        captureVersion=s.capture_version,
        status=s.status,
        surveyPurpose=s.survey_purpose,
        captureMethod=s.capture_method,
        assignedSurveyorSubject=s.assigned_surveyor_subject,
        assignedBySubject=s.assigned_by_subject,
        supersedesSurveyId=s.supersedes_survey_id,
        horizontalAccuracyTargetM=_f(s.horizontal_accuracy_target_m),
        notes=s.notes,
        assignmentInstructions=s.assignment_instructions,
        submittedAt=s.submitted_at,
        submittedGeometry=s.draft_geometry,
        points=[_point(p) for p in data.points],
        photos=[
            SurveyPhotoMetaResponse(
                id=p.id,
                contentType=p.content_type,
                sizeBytes=p.size_bytes,
                sha256=p.sha256,
                status=p.status,
                uploadedAt=p.uploaded_at,
            )
            for p in data.photos
        ],
        validation=_report(data.validation),
        nearbyParcels=[
            NearbyParcelResponse(
                id=n.id, parcelRef=n.parcel_ref, status=n.status, geometry=n.geometry
            )
            for n in data.nearby
        ],
        application=SurveyApplicationRefResponse(
            id=data.application.id,
            referenceNo=data.application.reference_no,
            status=_status(data.application.status),
            version=data.application.version,
            provisionalGeometry=data.application.provisional_geometry,
        ),
        review=_survey_review_record(data.review) if data.review else None,
        allowedActions=_survey_actions(
            principal, s.status, data.application.status, s.assigned_surveyor_subject
        ),
    )


@router.get(
    "/officer/surveys/{survey_id}/photos/{photo_id}/download",
    response_model=EvidenceDownloadResponse,
    summary="Short-lived private download grant for survey photo evidence",
    responses=_AUTH_RESPONSES,
)
async def photo_download(
    survey_id: UUID,
    photo_id: UUID,
    principal: PhotoReviewer,
    session: SessionDependency,
    settings: SettingsDependency,
) -> EvidenceDownloadResponse:
    url = await review.photo_download_url(session, principal, survey_id, photo_id)
    return EvidenceDownloadResponse(url=url, expiresInSeconds=settings.s3_presign_expiry_seconds)


async def _decide(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    survey_id: UUID,
    body: SurveyDecisionRequest,
    decision: str,
    key: str | None,
) -> SurveyDecisionResponse:
    result = await review.decide_survey(
        session,
        settings,
        principal,
        survey_id,
        decision=decision,
        expected_application_version=body.expected_application_version,
        expected_survey_version=body.expected_survey_version,
        reason=body.reason,
        internal_note=body.internal_note,
        key=key or "",
    )
    return SurveyDecisionResponse(
        surveyId=result.survey.id,
        surveyStatus=result.survey.status,
        applicationId=result.application.id,
        applicationStatus=_status(result.application.status),
        applicationVersion=result.application.version,
        review=_survey_review_record(result.review),
        replayed=result.replayed,
    )


@router.post(
    "/officer/surveys/{survey_id}/accept",
    response_model=SurveyDecisionResponse,
    summary="Accept submitted survey evidence for the registration decision",
    responses=_DECISION_RESPONSES,
)
async def accept_survey(
    survey_id: UUID,
    body: SurveyDecisionRequest,
    principal: SurveyAcceptor,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: IdempotencyKey = None,
) -> SurveyDecisionResponse:
    return await _decide(session, settings, principal, survey_id, body, "ACCEPTED", idempotency_key)


@router.post(
    "/officer/surveys/{survey_id}/request-correction",
    response_model=SurveyDecisionResponse,
    summary="Request a corrected survey revision (reason required)",
    responses=_DECISION_RESPONSES,
)
async def request_correction(
    survey_id: UUID,
    body: SurveyDecisionRequest,
    principal: SurveyCorrector,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: IdempotencyKey = None,
) -> SurveyDecisionResponse:
    return await _decide(
        session, settings, principal, survey_id, body, "CORRECTION_REQUESTED", idempotency_key
    )


@router.post(
    "/officer/surveys/{survey_id}/reject",
    response_model=SurveyDecisionResponse,
    summary="Reject submitted survey evidence (reason required; evidence retained)",
    responses=_DECISION_RESPONSES,
)
async def reject_survey(
    survey_id: UUID,
    body: SurveyDecisionRequest,
    principal: SurveyRejecter,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: IdempotencyKey = None,
) -> SurveyDecisionResponse:
    return await _decide(session, settings, principal, survey_id, body, "REJECTED", idempotency_key)


# ---------------------------------------------------------------------------
# Registration decisions
# ---------------------------------------------------------------------------
@router.post(
    "/officer/applications/{application_id}/approve-registration",
    response_model=RegistrationDecisionResultResponse,
    summary="Approve and register atomically: parcel, initial ownership and history",
    responses=_DECISION_RESPONSES,
)
async def approve_registration(
    application_id: UUID,
    body: ApproveRegistrationRequest,
    principal: RegistrationApprover,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: IdempotencyKey = None,
) -> RegistrationDecisionResultResponse:
    result = await review.approve_registration(
        session,
        settings,
        principal,
        application_id,
        expected_version=body.expected_version,
        interest_type=body.interest_type,
        approval_note=body.approval_note,
        internal_note=body.internal_note,
        key=idempotency_key or "",
    )
    return _registration_result(result)


@router.post(
    "/officer/applications/{application_id}/reject-registration",
    response_model=RegistrationDecisionResultResponse,
    summary="Reject the registration request (reason required; nothing is registered)",
    responses=_DECISION_RESPONSES,
)
async def reject_registration(
    application_id: UUID,
    body: RejectRegistrationRequest,
    principal: RegistrationRejecter,
    session: SessionDependency,
    idempotency_key: IdempotencyKey = None,
) -> RegistrationDecisionResultResponse:
    result = await review.reject_registration(
        session,
        principal,
        application_id,
        expected_version=body.expected_version,
        reason=body.reason,
        internal_note=body.internal_note,
        key=idempotency_key or "",
    )
    return _registration_result(result)


# ---------------------------------------------------------------------------
# Ownership
# ---------------------------------------------------------------------------
@router.get(
    "/parcels/{parcel_id}/ownership",
    response_model=ParcelOwnershipResponse,
    summary="Current interests and append-only ownership history of a parcel",
    responses=_AUTH_RESPONSES,
)
async def parcel_ownership(
    parcel_id: UUID, _principal: OwnershipReader, session: SessionDependency
) -> ParcelOwnershipResponse:
    parcel, interests, history = await review.parcel_ownership(session, parcel_id)
    return ParcelOwnershipResponse(
        parcel=_parcel_summary(parcel),
        interests=[_interest(i) for i in interests],
        history=[
            OwnershipHistoryResponse(
                ownershipInterestId=h.ownership_interest_id,
                eventType=h.event_type,
                effectiveOn=h.effective_on,
                recordedBySubject=h.recorded_by_subject,
                recordedAt=h.recorded_at,
            )
            for h in history
        ],
    )
