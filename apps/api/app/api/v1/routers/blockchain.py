"""PR1-M7 ledger anchoring routes.

Officer/admin only. Every route has a server-side capability guard that audits
denials. Ledger reads and writes go through the single `BlockchainGateway`.
Nothing here issues a certificate (M8) or transfers ownership (M9), and no
endpoint is public: public verification of certificates is M8.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routers.officer import officer_capability
from app.blockchain.gateway import BlockchainGateway, get_gateway
from app.core.config import Settings, get_settings
from app.core.security import Principal
from app.db.session import get_session
from app.repositories import anchoring as repo
from app.schemas.blockchain import (
    AnchorDetailResponse,
    AnchorListItem,
    AnchorRequest,
    AnchorRequestResponse,
    AttemptResponse,
    BlockchainStatusResponse,
    LedgerAnchorSummary,
    LedgerHealthResponse,
    ParcelLedgerResponse,
    VerificationResponse,
)
from app.services import anchoring, audit
from app.services.authorization import Capability

router = APIRouter(prefix="/api/v1", tags=["blockchain-anchoring"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]


def gateway_dependency(settings: SettingsDependency) -> BlockchainGateway:
    return get_gateway(settings)


GatewayDependency = Annotated[BlockchainGateway, Depends(gateway_dependency)]

StatusViewer = Annotated[
    Principal,
    Depends(
        officer_capability("LEDGER_STATUS_VIEWED", "PARCEL", Capability.BLOCKCHAIN_STATUS_VIEW)
    ),
]
AnchorRequester = Annotated[
    Principal,
    Depends(officer_capability("ANCHOR_REQUESTED", "PARCEL", Capability.BLOCKCHAIN_ANCHOR_REQUEST)),
]
Verifier = Annotated[
    Principal,
    Depends(
        officer_capability("LEDGER_VERIFICATION_PERFORMED", "PARCEL", Capability.BLOCKCHAIN_VERIFY)
    ),
]
Diagnostics = Annotated[
    Principal,
    Depends(
        # National-wide diagnostics (status counts, recent anchors): PR2-M1 requires
        # national scope, because the listing is not jurisdiction-filtered.
        officer_capability(
            "BLOCKCHAIN_DIAGNOSTICS_VIEWED",
            "BLOCKCHAIN",
            Capability.BLOCKCHAIN_TX_VIEW,
            national_only=True,
        )
    ),
]

_RESPONSES: dict[int | str, dict[str, str]] = {
    401: {"description": "Not authenticated."},
    403: {"description": "Capability missing."},
    404: {"description": "No such parcel or anchor."},
    409: {"description": "Parcel is not registered."},
}


def _summary(a: repo.AnchorRow) -> LedgerAnchorSummary:
    return LedgerAnchorSummary(
        anchorKey=a.anchor_key,
        anchorSchema=a.anchor_schema,
        payloadSha256=a.payload_sha256,
        geometrySha256=a.geometry_sha256,
        ownershipStateSha256=a.ownership_state_sha256,
        channel=a.channel_name,
        chaincode=a.chaincode_name,
        fabricTxId=a.fabric_tx_id,
        blockNumber=a.block_number,
        submittedAt=a.submitted_at,
        confirmedAt=a.confirmed_at,
        attemptCount=a.attempt_count,
        nextAttemptAt=a.next_attempt_at if a.status == "FAILED_RETRYABLE" else None,
        lastErrorClass=a.last_error_class,
    )


def _actions(principal: Principal, parcel_status: str, ledger_status: str) -> list[str]:
    held = set(principal.permissions)
    actions: list[str] = []
    if parcel_status == "REGISTERED" and Capability.BLOCKCHAIN_ANCHOR_REQUEST.value in held:
        if ledger_status == "NOT_ANCHORED":
            actions.append("REQUEST_ANCHOR")
        elif ledger_status in ("FAILED_RETRYABLE", "FAILED_PERMANENT"):
            actions.append("RETRY_ANCHOR")
    if ledger_status == "ANCHORED" and Capability.BLOCKCHAIN_VERIFY.value in held:
        actions.append("VERIFY")
    return actions


async def _ledger_view(
    session: AsyncSession, principal: Principal, parcel_id: UUID
) -> ParcelLedgerResponse:
    async with session.begin():
        parcel = await repo.registered_parcel(session, parcel_id)
        if parcel is None:
            raise anchoring.AnchoringError("parcel_not_found", "No such parcel.", http_status=404)
        anchor = await repo.find_anchor_for_parcel(session, parcel_id)
    return ParcelLedgerResponse(
        parcelId=parcel.parcel_id,
        parcelRef=parcel.parcel_ref,
        parcelStatus=parcel.status,
        ledgerStatus=parcel.ledger_status,  # type: ignore[arg-type]
        ledgerStatusLabel=anchoring.citizen_ledger_label(parcel.ledger_status),
        anchor=_summary(anchor) if anchor else None,
        allowedActions=_actions(principal, parcel.status, parcel.ledger_status),
    )


@router.get(
    "/parcels/{parcel_id}/ledger",
    response_model=ParcelLedgerResponse,
    summary="Ledger anchoring status of a parcel",
    responses=_RESPONSES,
)
async def parcel_ledger(
    parcel_id: UUID, principal: StatusViewer, session: SessionDependency
) -> ParcelLedgerResponse:
    return await _ledger_view(session, principal, parcel_id)


@router.post(
    "/parcels/{parcel_id}/ledger/anchor",
    response_model=AnchorRequestResponse,
    summary="Request (or retry) anchoring of a registered parcel. Idempotent.",
    responses=_RESPONSES,
)
async def request_anchor(
    parcel_id: UUID,
    body: AnchorRequest,
    principal: AnchorRequester,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
) -> AnchorRequestResponse:
    try:
        result = await anchoring.request_anchor(session, settings, principal, parcel_id)
    except anchoring.AnchoringError as exc:
        await audit.record_outside(
            session,
            principal,
            "ANCHOR_REQUESTED",
            audit.outcome_for(exc),
            "PARCEL",
            parcel_id,
            None,
            {"code": exc.code},
        )
        raise
    processed = False
    detail: str | None = None
    if body.process_now and settings.fabric_enabled and result.anchor.status != "ANCHORED":
        outcome = await anchoring.process_parcel_now(
            session, settings, gateway, principal, parcel_id
        )
        if outcome is not None:
            processed, detail = True, outcome.detail
        else:
            detail = "Queued: the anchoring worker is processing it."
    return AnchorRequestResponse(
        ledger=await _ledger_view(session, principal, parcel_id),
        created=result.created,
        replayed=result.replayed,
        resetFrom=result.reset_from,
        processed=processed,
        processDetail=detail,
    )


@router.post(
    "/parcels/{parcel_id}/ledger/verify",
    response_model=VerificationResponse,
    summary="Recompute the registration commitment and compare it with the ledger",
    responses=_RESPONSES,
)
async def verify_parcel(
    parcel_id: UUID,
    principal: Verifier,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
) -> VerificationResponse:
    report = await anchoring.verify_parcel(session, settings, gateway, principal, parcel_id)
    return VerificationResponse(
        result=report.result,
        parcelId=report.parcel_id,
        parcelRef=report.parcel_ref,
        ledgerStatus=report.ledger_status,  # type: ignore[arg-type]
        anchorKey=report.anchor_key,
        expectedPayloadSha256=report.expected_payload_sha256,
        recomputedPayloadSha256=report.recomputed_payload_sha256,
        ledgerPayloadSha256=report.ledger_payload_sha256,
        fabricTxId=report.fabric_tx_id,
        blockNumber=report.block_number,
        checks=report.checks,
        detail=report.detail,
        verifiedAt=report.verified_at,
    )


@router.get(
    "/blockchain/parcels/{parcel_id}/anchor",
    response_model=AnchorDetailResponse,
    summary="Administrator diagnostics for a parcel's anchor, with the attempt log",
    responses=_RESPONSES,
)
async def anchor_detail(
    parcel_id: UUID, _principal: Diagnostics, session: SessionDependency
) -> AnchorDetailResponse:
    async with session.begin():
        anchor = await repo.find_anchor_for_parcel(session, parcel_id)
        if anchor is None:
            raise anchoring.AnchoringError(
                "anchor_not_found", "This parcel has no anchoring record.", http_status=404
            )
        attempts = await repo.list_attempts(session, anchor.id)
    return AnchorDetailResponse(
        id=anchor.id,
        parcelId=anchor.parcel_id,
        parcelRef=anchor.parcel_ref,
        registrationDecisionId=anchor.registration_decision_id,
        status=anchor.status,  # type: ignore[arg-type]
        anchor=_summary(anchor),
        ledgerInput=anchor.ledger_input_dict,
        ledgerTxTimestamp=anchor.ledger_tx_timestamp,
        lastErrorDetail=anchor.last_error_detail,
        lastErrorAt=anchor.last_error_at,
        lockedBy=anchor.locked_by,
        lockedUntil=anchor.locked_until,
        requestedBySubject=anchor.requested_by_subject,
        createdAt=anchor.created_at,
        attempts=[
            AttemptResponse(
                attemptNo=t.attempt_no,
                operation=t.operation,
                workerId=t.worker_id,
                startedAt=t.started_at,
                finishedAt=t.finished_at,
                outcome=t.outcome,
                fabricTxId=t.fabric_tx_id,
                blockNumber=t.block_number,
                validationCode=t.validation_code,
                errorClass=t.error_class,
                errorSubmitted=t.error_submitted,
                errorDetail=t.error_detail,
            )
            for t in attempts
        ],
    )


@router.get(
    "/blockchain/status",
    response_model=BlockchainStatusResponse,
    summary="Administrator overview: ledger reachability and anchoring counts",
    responses=_RESPONSES,
)
async def blockchain_status(
    _principal: Diagnostics,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> BlockchainStatusResponse:
    health = await gateway.health()
    async with session.begin():
        counts = await repo.status_counts(session)
        recent = await repo.recent_anchors(session, limit)
    return BlockchainStatusResponse(
        ledger=LedgerHealthResponse(
            enabled=settings.fabric_enabled,
            reachable=health.ok,
            detail=health.detail,
            channel=settings.fabric_channel,
            chaincode=settings.fabric_chaincode,
            contractVersion=health.contract_version,
        ),
        counts=counts,
        recent=[
            AnchorListItem(
                id=a.id,
                parcelId=a.parcel_id,
                parcelRef=a.parcel_ref,
                status=a.status,  # type: ignore[arg-type]
                attemptCount=a.attempt_count,
                fabricTxId=a.fabric_tx_id,
                lastErrorClass=a.last_error_class,
                updatedAt=a.updated_at,
            )
            for a in recent
        ],
    )
