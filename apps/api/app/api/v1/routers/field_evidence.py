"""PR2-M3 field-evidence routes: surveyor capture evidence, supersede and audited download.

Case and proposal evidence are recorded through their own routes
(`/resurvey-cases/{id}/field-evidence`, `/boundary-corrections/{id}/field-evidence`).
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routers.m3_views import evidence_view
from app.authz.guards import permission_guard
from app.core.config import Settings, get_settings
from app.core.security import Principal, require_capability
from app.db.session import get_session
from app.schemas.m3 import (
    EvidenceDownloadResponse,
    EvidenceRecordedResponse,
    EvidenceSupersedeRequest,
)
from app.schemas.survey_qa import FieldEvidenceResponse
from app.services import field_evidence as service
from app.services.authorization import Capability

router = APIRouter(prefix="/api/v1", tags=["field-evidence"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]

C = Capability
#: The assigned surveyor records capture evidence (assignment-scoped, checked in service).
Capturer = Annotated[Principal, Depends(require_capability(C.SURVEY_CAPTURE.value))]
EvidenceWriter = Annotated[
    Principal,
    Depends(
        permission_guard(
            "FIELD_EVIDENCE_SUPERSEDED",
            "FIELD_EVIDENCE",
            C.SURVEY_CAPTURE,
            *service.CASE_EVIDENCE_WRITERS,
            *service.PROPOSAL_EVIDENCE_WRITERS,
        )
    ),
]
EvidenceReader = Annotated[
    Principal,
    Depends(
        permission_guard(
            "FIELD_EVIDENCE_ACCESS_GRANTED",
            "FIELD_EVIDENCE",
            *dict.fromkeys(service.SURVEY_EVIDENCE_READERS + service.CASE_EVIDENCE_READERS),
        )
    ),
]

_RESPONSES: dict[int | str, dict[str, str]] = {
    401: {"description": "Not authenticated."},
    403: {"description": "Not the assigned surveyor, permission missing, or outside scope."},
    404: {"description": "No such survey or evidence."},
    409: {"description": "The parent is closed or submitted, or stale version."},
    413: {"description": "File too large."},
    422: {"description": "Invalid input or file type."},
    503: {"description": "The evidence file is unavailable in storage."},
}


@router.post(
    "/surveys/{survey_id}/field-evidence",
    response_model=EvidenceRecordedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assigned surveyor: record field evidence while the survey is open for capture",
    responses=_RESPONSES,
)
async def add_survey_evidence(
    survey_id: UUID,
    principal: Capturer,
    session: SessionDependency,
    settings: SettingsDependency,
    expected_version: Annotated[int, Form(alias="expectedVersion", ge=1)],
    kind: Annotated[str, Form(pattern=r"^[A-Z_]{3,40}$")],
    description: Annotated[str, Form(min_length=1, max_length=2000)],
    party_role: Annotated[str | None, Form(alias="partyRole", max_length=120)] = None,
    acknowledgement: Annotated[str | None, Form(pattern=r"^[A-Z_]{3,20}$")] = None,
    longitude: Annotated[float | None, Form(ge=-180, le=180)] = None,
    latitude: Annotated[float | None, Form(ge=-90, le=90)] = None,
    file: Annotated[UploadFile | None, File()] = None,
    idempotency_key: IdempotencyKey = None,
) -> EvidenceRecordedResponse:
    result = await service.add_evidence(
        session,
        settings,
        principal,
        parent="SURVEY",
        parent_id=survey_id,
        data=service.EvidenceInput(
            kind, description, party_role, acknowledgement, longitude, latitude
        ),
        upload=file,
        expected_version=expected_version,
        key=idempotency_key or "",
    )
    return EvidenceRecordedResponse(evidence=evidence_view(result.item), replayed=result.replayed)


@router.post(
    "/field-evidence/{evidence_id}/supersede",
    response_model=FieldEvidenceResponse,
    summary="Supersede an evidence item (reason required; never edited or deleted)",
    responses=_RESPONSES,
)
async def supersede(
    evidence_id: UUID,
    body: EvidenceSupersedeRequest,
    principal: EvidenceWriter,
    session: SessionDependency,
) -> FieldEvidenceResponse:
    return evidence_view(
        await service.supersede_evidence(session, principal, evidence_id, reason=body.reason)
    )


@router.get(
    "/field-evidence/{evidence_id}/download",
    response_model=EvidenceDownloadResponse,
    summary="Short-lived private download grant for an evidence file (audited)",
    responses=_RESPONSES,
)
async def download(
    evidence_id: UUID,
    principal: EvidenceReader,
    session: SessionDependency,
    settings: SettingsDependency,
) -> EvidenceDownloadResponse:
    url = await service.download_url(session, principal, evidence_id)
    return EvidenceDownloadResponse(url=url, expiresInSeconds=settings.s3_presign_expiry_seconds)
