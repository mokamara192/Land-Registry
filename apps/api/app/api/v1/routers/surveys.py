"""PR1-M5 surveyor assignment, sync, evidence and submit-for-review routes.

Only the surveyor field surface lives here: listing own assignments, syncing
captured points, uploading private photo evidence and submitting for review.
Officer approval/registration (M6), Fabric (M7), certificates (M8) and transfers
(M9) are deliberately absent.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routers.gis import _report
from app.core.config import Settings, get_settings
from app.core.security import Principal, require_capability
from app.db.session import get_session
from app.repositories import cadastre as repo
from app.schemas.gis import SurveyPointResponse
from app.schemas.surveys import (
    AssignedSurveyListResponse,
    AssignedSurveyQaFeedback,
    AssignedSurveyResponse,
    SurveyPhotoResponse,
    SurveySubmitRequest,
    SurveySubmitResponse,
    SurveySyncRequest,
    SurveySyncResponse,
)
from app.services import surveys
from app.services.authorization import Capability

router = APIRouter(prefix="/api/v1/surveys", tags=["surveyor-workflow"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
Surveyor = Annotated[Principal, Depends(require_capability(Capability.SURVEY_VIEW_ASSIGNED.value))]
Syncer = Annotated[Principal, Depends(require_capability(Capability.SURVEY_SYNC.value))]
Submitter = Annotated[Principal, Depends(require_capability(Capability.SURVEY_SUBMIT.value))]

_AUTH_RESPONSES: dict[int | str, dict[str, str]] = {
    401: {"description": "Not authenticated."},
    403: {"description": "The caller's role or assignment does not permit this."},
}


def _opt(value: object) -> float | None:
    return float(value) if value is not None else None  # type: ignore[arg-type]


def _point(row: object) -> SurveyPointResponse:
    return SurveyPointResponse(
        sequence=row.sequence,  # type: ignore[attr-defined]
        latitude=row.latitude,  # type: ignore[attr-defined]
        longitude=row.longitude,  # type: ignore[attr-defined]
        altitudeM=_opt(row.altitude_m),  # type: ignore[attr-defined]
        horizontalAccuracyM=_opt(row.horizontal_accuracy_m),  # type: ignore[attr-defined]
        verticalAccuracyM=_opt(row.vertical_accuracy_m),  # type: ignore[attr-defined]
        capturedAt=row.captured_at,  # type: ignore[attr-defined]
        source=row.source,  # type: ignore[attr-defined]
    )


@router.get(
    "/assigned",
    response_model=AssignedSurveyListResponse,
    summary="List only the caller's open assignments",
    responses=_AUTH_RESPONSES,
)
async def assigned(
    principal: Surveyor,
    session: SessionDependency,
    updated_since: Annotated[datetime | None, Query(alias="updatedSince")] = None,
) -> AssignedSurveyListResponse:
    rows = await repo.list_assigned_surveys(session, principal.subject, updated_since)
    return AssignedSurveyListResponse(
        items=[
            AssignedSurveyResponse(
                id=r.id,
                surveyPurpose=r.survey_purpose,
                status=r.status,
                version=r.capture_version,
                captureMethod=r.capture_method,
                horizontalAccuracyTargetM=_opt(r.horizontal_accuracy_target_m),
                assignmentInstructions=r.assignment_instructions,
                pointCount=r.point_count,
                updatedAt=r.updated_at,
                qaFeedback=_qa_feedback(r),
            )
            for r in rows
        ]
    )


def _qa_feedback(row: object) -> AssignedSurveyQaFeedback | None:
    """PR2-M3 C-7: present only when the repository found the authoritative QA return."""
    revision = getattr(row, "qa_returned_revision", None)
    reason = getattr(row, "qa_return_reason", None)
    if revision is None or reason is None:
        return None
    return AssignedSurveyQaFeedback(status="QA_RETURNED", revision=revision, reason=reason)


@router.post(
    "/{survey_id}/sync",
    response_model=SurveySyncResponse,
    summary="Idempotently append a bounded batch of captured points",
    responses={
        **_AUTH_RESPONSES,
        404: {"description": "No such survey."},
        409: {"description": "Stale version, duplicate point, or closed survey."},
    },
)
async def sync(
    survey_id: UUID,
    body: SurveySyncRequest,
    principal: Syncer,
    session: SessionDependency,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> SurveySyncResponse:
    survey, points, replayed = await surveys.sync_points(
        session,
        principal,
        survey_id,
        body.expected_version,
        [p.model_dump() for p in body.points],
        idempotency_key or "",
    )
    return SurveySyncResponse(
        surveyId=survey.id,
        status=survey.status,
        version=survey.capture_version,
        points=[_point(p) for p in points],
        replayed=replayed,
    )


@router.post(
    "/{survey_id}/photos",
    response_model=SurveyPhotoResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload private field-photo evidence",
    responses={
        **_AUTH_RESPONSES,
        404: {"description": "No such survey."},
        409: {"description": "Stale version, closed survey, or reused idempotency key."},
        422: {"description": "Rejected media or missing idempotency key."},
    },
)
async def photo(
    survey_id: UUID,
    principal: Syncer,
    session: SessionDependency,
    settings: SettingsDependency,
    expected_version: Annotated[int, Form(alias="expectedVersion", ge=1)],
    file: Annotated[UploadFile, File()],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> SurveyPhotoResponse:
    result = await surveys.upload_photo(
        session, settings, principal, survey_id, expected_version, file, idempotency_key or ""
    )
    return SurveyPhotoResponse(
        id=result.id,
        contentType=result.content_type,
        sizeBytes=result.size_bytes,
        sha256=result.sha256,
        uploadedAt=result.uploaded_at,
        surveyVersion=result.version,
        replayed=result.replayed,
    )


@router.post(
    "/{survey_id}/submit",
    response_model=SurveySubmitResponse,
    summary="Submit a validated survey for later review",
    responses={
        **_AUTH_RESPONSES,
        404: {"description": "No such survey."},
        409: {"description": "Stale version or already submitted."},
        422: {"description": "Incomplete or invalid survey."},
    },
)
async def submit(
    survey_id: UUID,
    body: SurveySubmitRequest,
    principal: Submitter,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> SurveySubmitResponse:
    survey, report, replayed = await surveys.submit(
        session, settings, principal, survey_id, body.expected_version, idempotency_key or ""
    )
    return SurveySubmitResponse(
        id=survey.id,
        status=survey.status,
        version=survey.capture_version,
        submittedAt=survey.submitted_at,
        validation=_report(report),
        replayed=replayed,
    )
