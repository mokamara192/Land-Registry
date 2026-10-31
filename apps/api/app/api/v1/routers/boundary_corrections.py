"""PR2-M3 boundary-correction PROPOSAL routes (ADR-0022 C-2).

There is deliberately no approve or apply route: applying a correction to a registered
parcel needs PR2-M4 maker-checker and the PR2-M10 BOUNDARY_VERSIONED ledger event.
Proposals are created from a resurvey case (`POST /api/v1/resurvey-cases/{id}/
boundary-proposals`).
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routers.m3_views import evidence_view, proposal_summary, proposal_view
from app.authz.guards import permission_guard
from app.core.config import Settings, get_settings
from app.core.security import Principal
from app.db.session import get_session
from app.schemas.m3 import (
    EvidenceRecordedResponse,
    ProposalDetailResponse,
    ProposalListResponse,
    ProposalNoteRequest,
    ProposalTransitionRequest,
)
from app.services import boundary_corrections as service
from app.services import field_evidence
from app.services.authorization import Capability

router = APIRouter(prefix="/api/v1/boundary-corrections", tags=["boundary-corrections"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]

C = Capability
ProposalReader = Annotated[
    Principal,
    Depends(
        permission_guard(
            "BOUNDARY_PROPOSAL_VIEWED", "BOUNDARY_CORRECTION", *service.PROPOSAL_READ_PERMISSIONS
        )
    ),
]
ProposalReviewer = Annotated[
    Principal,
    Depends(
        permission_guard("BOUNDARY_PROPOSAL_REVIEWED", "BOUNDARY_CORRECTION", C.CORRECTION_REVIEW)
    ),
]
ProposalRequester = Annotated[
    Principal,
    Depends(
        permission_guard("BOUNDARY_PROPOSAL_WITHDRAWN", "BOUNDARY_CORRECTION", C.CORRECTION_REQUEST)
    ),
]
ProposalEvidenceWriter = Annotated[
    Principal,
    Depends(
        permission_guard(
            "FIELD_EVIDENCE_RECORDED",
            "BOUNDARY_CORRECTION",
            *field_evidence.PROPOSAL_EVIDENCE_WRITERS,
        )
    ),
]

_RESPONSES: dict[int | str, dict[str, str]] = {
    401: {"description": "Not authenticated."},
    403: {"description": "Permission missing, outside jurisdiction, or separation of duties."},
    404: {"description": "No such proposal."},
    409: {"description": "Wrong state or stale version."},
    422: {"description": "Missing reason or invalid input."},
}


async def _detail(
    session: AsyncSession, principal: Principal, proposal_id: UUID
) -> ProposalDetailResponse:
    d = await service.proposal_detail(session, proposal_id)
    return proposal_view(d.proposal, d.events, d.evidence, service.allowed_actions(principal, d))


@router.get(
    "", response_model=ProposalListResponse, summary="Boundary proposals in your jurisdiction"
)
async def list_proposals(
    principal: ProposalReader,
    session: SessionDependency,
    proposal_status: Annotated[
        str | None, Query(alias="status", pattern=r"^(REQUESTED|UNDER_REVIEW|REJECTED|WITHDRAWN)$")
    ] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 25,
) -> ProposalListResponse:
    rows, total = await service.list_proposals(
        session, principal, status=proposal_status, page=page, page_size=page_size
    )
    return ProposalListResponse(
        items=[proposal_summary(r) for r in rows], page=page, pageSize=page_size, total=total
    )


@router.get(
    "/{proposal_id}",
    response_model=ProposalDetailResponse,
    summary="One boundary PROPOSAL: current vs proposed geometry and hashes, history",
    responses=_RESPONSES,
)
async def proposal_detail(
    proposal_id: UUID, principal: ProposalReader, session: SessionDependency
) -> ProposalDetailResponse:
    return await _detail(session, principal, proposal_id)


@router.post(
    "/{proposal_id}/start-review",
    response_model=ProposalDetailResponse,
    summary="Start reviewing a proposal (never the requester or the resurvey surveyor)",
    responses=_RESPONSES,
)
async def start_review(
    proposal_id: UUID,
    body: ProposalTransitionRequest,
    principal: ProposalReviewer,
    session: SessionDependency,
) -> ProposalDetailResponse:
    await service.start_review(
        session, principal, proposal_id, expected_version=body.expected_version
    )
    return await _detail(session, principal, proposal_id)


@router.post(
    "/{proposal_id}/reject",
    response_model=ProposalDetailResponse,
    summary="Reject a proposal under review (reason required)",
    responses=_RESPONSES,
)
async def reject(
    proposal_id: UUID,
    body: ProposalTransitionRequest,
    principal: ProposalReviewer,
    session: SessionDependency,
) -> ProposalDetailResponse:
    await service.reject(
        session,
        principal,
        proposal_id,
        expected_version=body.expected_version,
        reason=body.reason or "",
    )
    return await _detail(session, principal, proposal_id)


@router.post(
    "/{proposal_id}/withdraw",
    response_model=ProposalDetailResponse,
    summary="Withdraw your own proposal (reason required)",
    responses=_RESPONSES,
)
async def withdraw(
    proposal_id: UUID,
    body: ProposalTransitionRequest,
    principal: ProposalRequester,
    session: SessionDependency,
) -> ProposalDetailResponse:
    await service.withdraw(
        session,
        principal,
        proposal_id,
        expected_version=body.expected_version,
        reason=body.reason or "",
    )
    return await _detail(session, principal, proposal_id)


@router.post(
    "/{proposal_id}/notes",
    response_model=ProposalDetailResponse,
    summary="Add a review note to an open proposal (append-only)",
    responses=_RESPONSES,
)
async def add_note(
    proposal_id: UUID,
    body: ProposalNoteRequest,
    principal: ProposalReader,
    session: SessionDependency,
) -> ProposalDetailResponse:
    await service.add_note(session, principal, proposal_id, note=body.note)
    return await _detail(session, principal, proposal_id)


@router.post(
    "/{proposal_id}/field-evidence",
    response_model=EvidenceRecordedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record field evidence on an open proposal (optional PDF / JPEG / PNG file)",
    responses=_RESPONSES,
)
async def add_proposal_evidence(
    proposal_id: UUID,
    principal: ProposalEvidenceWriter,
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
        parent="BOUNDARY_CORRECTION",
        parent_id=proposal_id,
        data=field_evidence.EvidenceInput(
            kind, description, party_role, acknowledgement, longitude, latitude
        ),
        upload=file,
        expected_version=None,
        key=idempotency_key or "",
    )
    return EvidenceRecordedResponse(evidence=evidence_view(result.item), replayed=result.replayed)
