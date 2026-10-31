"""PR2-M3 resurvey-case routes (resolves ADR-0022 OI-9).

Every route uses the audited permission + jurisdiction guard; a case is where its parcel
is. Lists are filtered by jurisdiction in SQL. None of these routes changes the parcel,
its geometry, status, geometry history or registration anchor.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routers.gis import _report
from app.api.v1.routers.m3_views import (
    case_review_view,
    case_view,
    evidence_view,
    proposal_summary,
    proposal_view,
)
from app.authz.guards import permission_guard
from app.core.config import Settings, get_settings
from app.core.security import Principal
from app.db.session import get_session
from app.schemas.m3 import (
    CaseCreateResponse,
    CaseDecisionResponse,
    CaseDetailResponse,
    CaseEventResponse,
    CaseListResponse,
    CaseSummaryResponse,
    CaseSurveyResponse,
    CloseRequest,
    EvidenceRecordedResponse,
    ProposalCreateRequest,
    ProposalCreateResponse,
    ResurveyAssignRequest,
    ResurveyCaseCreateRequest,
    ResurveyDecisionRequest,
)
from app.services import boundary_corrections, field_evidence, resurvey
from app.services.authorization import Capability

router = APIRouter(prefix="/api/v1/resurvey-cases", tags=["resurvey-cases"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]

C = Capability
CaseReader = Annotated[
    Principal,
    Depends(
        permission_guard("RESURVEY_CASE_VIEWED", "RESURVEY_CASE", *resurvey.CASE_READ_PERMISSIONS)
    ),
]
CaseCreator = Annotated[
    Principal, Depends(permission_guard("RESURVEY_CASE_CREATED", "RESURVEY_CASE", C.SURVEY_ASSIGN))
]
CaseAssigner = Annotated[
    Principal,
    Depends(permission_guard("RESURVEY_SURVEY_ASSIGNED", "RESURVEY_CASE", C.SURVEY_ASSIGN)),
]
CaseReviewer = Annotated[
    Principal,
    Depends(permission_guard("RESURVEY_SURVEY_DECIDED", "RESURVEY_CASE", C.SURVEY_REVIEW)),
]
CaseCloser = Annotated[
    Principal, Depends(permission_guard("RESURVEY_CASE_CLOSED", "RESURVEY_CASE", C.SURVEY_ASSIGN))
]
ProposalRequester = Annotated[
    Principal,
    Depends(permission_guard("BOUNDARY_PROPOSAL_REQUESTED", "RESURVEY_CASE", C.CORRECTION_REQUEST)),
]
CaseEvidenceWriter = Annotated[
    Principal,
    Depends(
        permission_guard(
            "FIELD_EVIDENCE_RECORDED", "RESURVEY_CASE", *field_evidence.CASE_EVIDENCE_WRITERS
        )
    ),
]

_RESPONSES: dict[int | str, dict[str, str]] = {
    401: {"description": "Not authenticated."},
    403: {"description": "Permission missing, outside jurisdiction, or separation of duties."},
    404: {"description": "No such case, parcel or survey."},
    409: {"description": "Wrong state, stale version or Idempotency-Key reuse."},
    422: {"description": "Invalid input, missing reason or key."},
}


@router.get("", response_model=CaseListResponse, summary="Resurvey cases in your jurisdiction")
async def list_cases(
    principal: CaseReader,
    session: SessionDependency,
    case_status: Annotated[
        str | None, Query(alias="status", pattern=r"^(OPEN|SURVEY_ACCEPTED|CLOSED)$")
    ] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 25,
) -> CaseListResponse:
    rows, total = await resurvey.list_cases(
        session, principal, status=case_status, page=page, page_size=page_size
    )
    return CaseListResponse(
        items=[case_view(r) for r in rows], page=page, pageSize=page_size, total=total
    )


@router.post(
    "",
    response_model=CaseCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Open a parcel-only resurvey case for a REGISTERED parcel",
    responses=_RESPONSES,
)
async def create_case(
    body: ResurveyCaseCreateRequest,
    principal: CaseCreator,
    session: SessionDependency,
    idempotency_key: IdempotencyKey = None,
) -> CaseCreateResponse:
    result = await resurvey.create_case(
        session,
        principal,
        parcel_ref=body.parcel_ref,
        reason=body.reason,
        key=idempotency_key or "",
    )
    return CaseCreateResponse(case=case_view(result.case), replayed=result.replayed)


@router.get(
    "/{case_id}",
    response_model=CaseDetailResponse,
    summary="One resurvey case: surveys, QA basis, registry decisions, evidence, proposals",
    responses=_RESPONSES,
)
async def case_detail(
    case_id: UUID,
    principal: CaseReader,
    session: SessionDependency,
    settings: SettingsDependency,
) -> CaseDetailResponse:
    d = await resurvey.case_detail(session, settings, principal, case_id)
    return CaseDetailResponse(
        case=case_view(d.case),
        parcelStatus=d.case.parcel_status,
        acceptedSurveyReviewId=d.case.accepted_survey_review_id,
        surveys=[
            CaseSurveyResponse(
                id=s.survey.id,
                revision=s.survey.revision,
                captureVersion=s.survey.capture_version,
                status=s.survey.status,
                assignedSurveyorSubject=s.survey.assigned_surveyor_subject,
                captureMethod=s.survey.capture_method,
                pointCount=s.survey.point_count,
                submittedAt=s.survey.submitted_at,
                submittedGeometry=s.survey.draft_geometry,
                qaBasis=s.qa_basis,
                review=case_review_view(s.review) if s.review else None,
            )
            for s in d.surveys
        ],
        validation=_report(d.validation) if d.validation is not None else None,
        events=[
            CaseEventResponse(
                eventType=e.event_type,
                surveyId=e.survey_id,
                actorSubject=e.actor_subject,
                detail=e.detail,
                recordedAt=e.recorded_at,
            )
            for e in d.events
        ],
        evidence=[evidence_view(e) for e in d.evidence],
        proposals=[proposal_summary(p) for p in d.proposals],
        allowedActions=resurvey.allowed_actions(principal, d),
    )


@router.post(
    "/{case_id}/surveys",
    response_model=CaseSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assign a parcel-only RESURVEY of the case parcel to a surveyor",
    responses=_RESPONSES,
)
async def assign_survey(
    case_id: UUID,
    body: ResurveyAssignRequest,
    principal: CaseAssigner,
    session: SessionDependency,
) -> CaseSummaryResponse:
    case = await resurvey.assign_survey(
        session,
        principal,
        case_id,
        surveyor_subject=body.assigned_surveyor_subject,
        capture_method=body.capture_method,
        accuracy_target_m=(
            Decimal(str(body.horizontal_accuracy_target_m))
            if body.horizontal_accuracy_target_m is not None
            else None
        ),
        instructions=body.instructions,
        expected_version=body.expected_case_version,
    )
    return case_view(case)


async def _decide(
    decision: str,
    case_id: UUID,
    survey_id: UUID,
    body: ResurveyDecisionRequest,
    principal: Principal,
    session: AsyncSession,
    settings: Settings,
    key: str | None,
) -> CaseDecisionResponse:
    case, review, replayed = await resurvey.decide_survey(
        session,
        settings,
        principal,
        case_id,
        survey_id,
        decision=decision,
        expected_case_version=body.expected_case_version,
        expected_survey_version=body.expected_survey_version,
        reason=body.reason,
        internal_note=body.internal_note,
        key=key or "",
    )
    return CaseDecisionResponse(
        case=case_view(case), review=case_review_view(review), replayed=replayed
    )


@router.post(
    "/{case_id}/surveys/{survey_id}/accept",
    response_model=CaseDecisionResponse,
    summary="Registry review: accept a QA-approved resurvey (records evidence only)",
    responses=_RESPONSES,
)
async def accept_survey(
    case_id: UUID,
    survey_id: UUID,
    body: ResurveyDecisionRequest,
    principal: CaseReviewer,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: IdempotencyKey = None,
) -> CaseDecisionResponse:
    return await _decide(
        "ACCEPTED", case_id, survey_id, body, principal, session, settings, idempotency_key
    )


@router.post(
    "/{case_id}/surveys/{survey_id}/request-correction",
    response_model=CaseDecisionResponse,
    summary="Registry review: request a corrected resurvey revision (reason required)",
    responses=_RESPONSES,
)
async def request_correction(
    case_id: UUID,
    survey_id: UUID,
    body: ResurveyDecisionRequest,
    principal: CaseReviewer,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: IdempotencyKey = None,
) -> CaseDecisionResponse:
    return await _decide(
        "CORRECTION_REQUESTED",
        case_id,
        survey_id,
        body,
        principal,
        session,
        settings,
        idempotency_key,
    )


@router.post(
    "/{case_id}/surveys/{survey_id}/reject",
    response_model=CaseDecisionResponse,
    summary="Registry review: reject a resurvey (reason required; evidence retained)",
    responses=_RESPONSES,
)
async def reject_survey(
    case_id: UUID,
    survey_id: UUID,
    body: ResurveyDecisionRequest,
    principal: CaseReviewer,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: IdempotencyKey = None,
) -> CaseDecisionResponse:
    return await _decide(
        "REJECTED", case_id, survey_id, body, principal, session, settings, idempotency_key
    )


@router.post(
    "/{case_id}/close",
    response_model=CaseSummaryResponse,
    summary="Close a resurvey case (reason required; no open survey or proposal)",
    responses=_RESPONSES,
)
async def close_case(
    case_id: UUID, body: CloseRequest, principal: CaseCloser, session: SessionDependency
) -> CaseSummaryResponse:
    return case_view(
        await resurvey.close_case(
            session, principal, case_id, reason=body.reason, expected_version=body.expected_version
        )
    )


@router.post(
    "/{case_id}/boundary-proposals",
    response_model=ProposalCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a boundary-correction PROPOSAL from the accepted resurvey (never applied)",
    responses=_RESPONSES,
)
async def create_proposal(
    case_id: UUID,
    body: ProposalCreateRequest,
    principal: ProposalRequester,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: IdempotencyKey = None,
) -> ProposalCreateResponse:
    result = await boundary_corrections.create_proposal(
        session, settings, principal, case_id, reason=body.reason, key=idempotency_key or ""
    )
    detail = await boundary_corrections.proposal_detail(session, result.proposal.id)
    return ProposalCreateResponse(
        proposal=proposal_view(
            detail.proposal,
            detail.events,
            detail.evidence,
            boundary_corrections.allowed_actions(principal, detail),
        ),
        replayed=result.replayed,
    )


@router.post(
    "/{case_id}/field-evidence",
    response_model=EvidenceRecordedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record field evidence on a resurvey case (optional PDF / JPEG / PNG file)",
    responses=_RESPONSES,
)
async def add_case_evidence(
    case_id: UUID,
    principal: CaseEvidenceWriter,
    session: SessionDependency,
    settings: SettingsDependency,
    kind: Annotated[str, Form(pattern=r"^[A-Z_]{3,40}$")],
    description: Annotated[str, Form(min_length=1, max_length=2000)],
    party_role: Annotated[str | None, Form(alias="partyRole", max_length=120)] = None,
    acknowledgement: Annotated[str | None, Form(pattern=r"^[A-Z_]{3,20}$")] = None,
    longitude: Annotated[float | None, Form(ge=-180, le=180)] = None,
    latitude: Annotated[float | None, Form(ge=-90, le=90)] = None,
    file: Annotated[UploadFile | None, File()] = None,
    idempotency_key: IdempotencyKey = None,
) -> EvidenceRecordedResponse:
    result = await field_evidence.add_evidence(
        session,
        settings,
        principal,
        parent="RESURVEY_CASE",
        parent_id=case_id,
        data=field_evidence.EvidenceInput(
            kind, description, party_role, acknowledgement, longitude, latitude
        ),
        upload=file,
        expected_version=None,
        key=idempotency_key or "",
    )
    return EvidenceRecordedResponse(evidence=evidence_view(result.item), replayed=result.replayed)
