"""PR1-M9 ownership transfer routes (citizen, officer, administrator).

Every route has a server-side capability guard; officer guards record denials
in the audit trail. Citizens act only on parcels they currently own and see
only transfers they requested, or APPROVED transfers to them (object-level
checks, 404 otherwise). There is no public transfer route, no people search
and no public ownership history.

PROTOTYPE: a transfer is a prototype workflow record, not a legal conveyance.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routers.certificates import _summary as certificate_summary
from app.api.v1.routers.officer import officer_capability
from app.blockchain.gateway import BlockchainGateway, get_gateway
from app.core.config import Settings, get_settings
from app.core.errors import DomainError
from app.core.security import Principal, require_capability
from app.db.session import get_session
from app.repositories import certificates as cert_repo
from app.repositories import transfers as repo
from app.schemas.transfers import (
    ActiveTransferSummary,
    ApproveTransferRequest,
    CancelTransferRequest,
    CitizenTransfer,
    CitizenTransferList,
    CreateTransferRequest,
    Holding,
    HoldingList,
    InterestHistoryItem,
    ParcelTransfersResponse,
    RecipientCodeResponse,
    RecipientPreviewResponse,
    RejectTransferRequest,
    ReplacementCertificateRequest,
    ReplacementCertificateResponse,
    ResolveRecipientRequest,
    RetryTransferAnchorRequest,
    StartTransferReviewRequest,
    TransferAnchorResponse,
    TransferAttemptResponse,
    TransferDecisionResponse,
    TransferDecisionResultResponse,
    TransferDetail,
    TransferEventResponse,
    TransferQueueItem,
    TransferQueueResponse,
    TransferVerificationResponse,
)
from app.services import anchoring, audit
from app.services import transfers as service
from app.services.authorization import Capability
from app.services.name_masking import mask_name
from app.services.storage import ObjectStorageService, get_object_storage

router = APIRouter(prefix="/api/v1", tags=["ownership-transfers"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]


def gateway_dependency(settings: SettingsDependency) -> BlockchainGateway:
    return get_gateway(settings)


def storage_dependency() -> ObjectStorageService:
    return get_object_storage()


GatewayDependency = Annotated[BlockchainGateway, Depends(gateway_dependency)]
StorageDependency = Annotated[ObjectStorageService, Depends(storage_dependency)]

CitizenRequester = Annotated[
    Principal, Depends(require_capability(Capability.TRANSFER_REQUEST.value))
]
CitizenHolder = Annotated[Principal, Depends(require_capability(Capability.PARCEL_VIEW_OWN.value))]
TransferViewer = Annotated[
    Principal,
    Depends(
        officer_capability(
            "TRANSFER_VIEWED",
            "OWNERSHIP_TRANSFER",
            Capability.TRANSFER_REVIEW,
            Capability.RECORD_VIEW_NATIONAL,
        )
    ),
]
ParcelTransferViewer = Annotated[
    Principal,
    Depends(
        officer_capability(
            "TRANSFER_VIEWED",
            "PARCEL",
            Capability.TRANSFER_REVIEW,
            Capability.RECORD_VIEW_NATIONAL,
        )
    ),
]
TransferReviewer = Annotated[
    Principal,
    Depends(
        officer_capability(
            "TRANSFER_REVIEW_STARTED", "OWNERSHIP_TRANSFER", Capability.TRANSFER_REVIEW
        )
    ),
]
TransferApprover = Annotated[
    Principal,
    Depends(
        officer_capability("TRANSFER_APPROVED", "OWNERSHIP_TRANSFER", Capability.TRANSFER_APPROVE)
    ),
]
TransferRejecter = Annotated[
    Principal,
    Depends(
        officer_capability("TRANSFER_REJECTED", "OWNERSHIP_TRANSFER", Capability.TRANSFER_APPROVE)
    ),
]
TransferAnchorRetrier = Annotated[
    Principal,
    Depends(
        officer_capability(
            "TRANSFER_ANCHOR_RETRY_REQUESTED",
            "OWNERSHIP_TRANSFER",
            Capability.BLOCKCHAIN_ANCHOR_REQUEST,
        )
    ),
]
TransferVerifier = Annotated[
    Principal,
    Depends(
        officer_capability(
            "TRANSFER_VERIFICATION_PERFORMED", "OWNERSHIP_TRANSFER", Capability.BLOCKCHAIN_VERIFY
        )
    ),
]
ReplacementIssuer = Annotated[
    Principal,
    Depends(
        officer_capability(
            "TRANSFER_REPLACEMENT_CERTIFICATE_REQUESTED",
            "OWNERSHIP_TRANSFER",
            Capability.CERTIFICATE_ISSUE,
        )
    ),
]

_RESPONSES: dict[int | str, dict[str, str]] = {
    401: {"description": "Not authenticated."},
    403: {"description": "Capability missing, not the current owner, or a party to the transfer."},
    404: {"description": "No such transfer, parcel or recipient."},
    409: {"description": "Stale ownership, already pending or decided, or not eligible."},
    422: {"description": "Missing Idempotency-Key, reason or invalid input."},
    429: {"description": "Too many recipient code lookups."},
}


# ---------------------------------------------------------------------------
# Mapping
# ---------------------------------------------------------------------------
def _held(principal: Principal) -> set[str]:
    return set(principal.permissions)


def _share(numerator: int, denominator: int) -> str:
    return f"{numerator}/{denominator}"


def _interest(i: repo.InterestRow) -> InterestHistoryItem:
    return InterestHistoryItem(
        id=i.id,
        party_type=i.party_type,
        party_name=i.party_name,
        interest_type=i.interest_type,
        share=_share(i.share_numerator, i.share_denominator),
        start_date=i.start_date,
        end_date=i.end_date,
        is_current=i.is_current,
        source_event=i.source_event,
        transfer_ref=i.transfer_ref,
        closed_by_transfer_ref=i.closed_by_transfer_ref,
        end_reason=i.end_reason,
    )


def _queue_item(t: repo.TransferRow, anchor: repo.TransferAnchorRow | None) -> TransferQueueItem:
    return TransferQueueItem(
        id=t.id,
        transfer_ref=t.transfer_ref,
        parcel_id=t.parcel_id,
        parcel_ref=t.parcel_ref,
        status=t.status,  # type: ignore[arg-type]
        version=t.version,
        requested_at=t.requested_at,
        transferor_name=t.from_display_name,
        transferee_name=t.to_display_name,
        effective_date=t.effective_date,
        ledger_status=anchor.status if anchor else "NOT_ANCHORED",  # type: ignore[arg-type]
    )


def _anchor(a: repo.TransferAnchorRow) -> TransferAnchorResponse:
    return TransferAnchorResponse(
        anchor_key=a.anchor_key,
        anchor_schema=a.anchor_schema,
        status=a.status,  # type: ignore[arg-type]
        payload_sha256=a.payload_sha256,
        ownership_state_sha256=a.ownership_state_sha256,
        channel=a.channel_name,
        chaincode=a.chaincode_name,
        chaincode_function=a.chaincode_function,
        fabric_tx_id=a.fabric_tx_id,
        block_number=a.block_number,
        ledger_tx_timestamp=a.ledger_tx_timestamp,
        submitted_at=a.submitted_at,
        confirmed_at=a.confirmed_at,
        attempt_count=a.attempt_count,
        next_attempt_at=a.next_attempt_at if a.status == "FAILED_RETRYABLE" else None,
        last_error_class=a.last_error_class,
        ledger_input=a.ledger_input_dict,
    )


def _actions(
    principal: Principal,
    t: repo.TransferRow,
    anchor: repo.TransferAnchorRow | None,
    replacements: list[cert_repo.CertificateRow],
) -> list[str]:
    held = _held(principal)
    actions: list[str] = []
    if t.status == "SUBMITTED" and Capability.TRANSFER_REVIEW.value in held:
        actions.append("START_REVIEW")
    if t.status == "UNDER_REVIEW" and Capability.TRANSFER_APPROVE.value in held:
        actions.append("APPROVE_TRANSFER")
    if t.status in ("SUBMITTED", "UNDER_REVIEW") and Capability.TRANSFER_APPROVE.value in held:
        actions.append("REJECT_TRANSFER")
    if (
        anchor is not None
        and anchor.status == "ANCHORED"
        and (Capability.BLOCKCHAIN_VERIFY.value in held)
    ):
        actions.append("VERIFY_TRANSFER")
    if (
        anchor is not None
        and anchor.status in ("FAILED_RETRYABLE", "FAILED_PERMANENT")
        and Capability.BLOCKCHAIN_ANCHOR_REQUEST.value in held
    ):
        actions.append("RETRY_ANCHOR")
    if (
        t.status == "APPROVED"
        and anchor is not None
        and anchor.status == "ANCHORED"
        and not any(c.status in ("PREPARING", "PENDING_ANCHOR", "ISSUED") for c in replacements)
        and Capability.CERTIFICATE_ISSUE.value in held
    ):
        actions.append("ISSUE_REPLACEMENT")
    return actions


async def _detail(session: AsyncSession, principal: Principal, transfer_id: UUID) -> TransferDetail:
    async with session.begin():
        t = await repo.get_transfer(session, transfer_id)
        if t is None:
            raise service.TransferError("transfer_not_found", "No such transfer.", http_status=404)
        ownership = await repo.parcel_ownership(session, t.parcel_id)
        assert ownership is not None
        history = await repo.ownership_chronology(session, t.parcel_id)
        decision = await repo.find_decision(session, transfer_id)
        anchor = await repo.find_anchor(session, transfer_id)
        attempts = await repo.list_attempts(session, anchor.id) if anchor else []
        events = await repo.list_events(session, transfer_id)
        previous = (
            await cert_repo.get_certificate(session, t.superseded_certificate_id)
            if t.superseded_certificate_id
            else None
        )
        current = await cert_repo.find_live_certificate(session, t.parcel_id)
        replacements = await cert_repo.find_for_transfer(session, transfer_id)
        issues = {
            c.id: await cert_repo.find_ledger_event(session, c.id, "ISSUE")
            for c in [x for x in (previous, current) if x is not None] + replacements
        }
        warnings: list[str] = []
        if t.status in repo.ACTIVE_STATUSES:
            if ownership.current_state_ref != t.expected_ownership_state_ref or not any(
                i.id == t.from_interest_id for i in ownership.current
            ):
                warnings.append("ownership_changed_since_request")
            warnings += await service.integrity_problems(session, ownership)
            warnings += await service.certificate_problems(session, t.parcel_id)
    if anchor is not None and anchor.status == "FAILED_PERMANENT":
        warnings.append("transfer_anchor_failed_permanent")
    elif t.status == "APPROVED" and (anchor is None or anchor.status != "ANCHORED"):
        warnings.append("transfer_anchor_pending")
    if t.status == "APPROVED" and not any(c.status == "ISSUED" for c in replacements):
        warnings.append("replacement_certificate_pending")
    return TransferDetail(
        id=t.id,
        transfer_ref=t.transfer_ref,
        status=t.status,  # type: ignore[arg-type]
        version=t.version,
        parcel_id=t.parcel_id,
        parcel_ref=t.parcel_ref,
        district=ownership.district_name,
        community=ownership.community_name,
        area_sqm=ownership.area_sqm,
        registration_ledger_status=ownership.ledger_status,  # type: ignore[arg-type]
        transferor_name=t.from_display_name,
        transferee_name=t.to_display_name,
        transferee_recipient_code=t.to_recipient_ref,
        interest_type=t.interest_type,
        share=_share(t.share_numerator, t.share_denominator),
        notes=t.notes,
        requested_by_subject=t.requested_by_subject,
        requested_at=t.requested_at,
        expected_ownership_state_ref=t.expected_ownership_state_ref,
        new_ownership_state_ref=t.to_ownership_state_ref,
        current_ownership_state_ref=ownership.current_state_ref,
        request_sha256=t.request_sha256,
        request=t.request,
        review_started_at=t.review_started_at,
        review_started_by_subject=t.review_started_by_subject,
        approved_at=t.approved_at,
        effective_date=t.effective_date,
        cancelled_at=t.cancelled_at,
        current_ownership=[_interest(i) for i in ownership.current],
        ownership_history=[_interest(i) for i in history],
        decision=(
            TransferDecisionResponse(
                decision=decision.decision,  # type: ignore[arg-type]
                reason=decision.reason,
                internal_note=decision.internal_note,
                registration_check=decision.registration_check,
                previous_transfer_check=decision.previous_transfer_check,
                decided_by_subject=decision.decided_by_subject,
                decided_at=decision.decided_at,
            )
            if decision
            else None
        ),
        ledger_status=anchor.status if anchor else "NOT_ANCHORED",  # type: ignore[arg-type]
        anchor=_anchor(anchor) if anchor else None,
        attempts=[
            TransferAttemptResponse(
                **{k: getattr(a, k) for k in TransferAttemptResponse.model_fields}
            )
            for a in attempts
        ],
        events=[
            TransferEventResponse(
                event_type=e.event_type,
                from_status=e.from_status,
                to_status=e.to_status,
                occurred_at=e.occurred_at,
                actor_subject=e.actor_subject,
                details=e.details,
            )
            for e in events
        ],
        previous_certificate=certificate_summary(previous, issues.get(previous.id))
        if previous
        else None,
        current_certificate=certificate_summary(current, issues.get(current.id))
        if current
        else None,
        replacement_certificates=[certificate_summary(c, issues.get(c.id)) for c in replacements],
        warnings=sorted(set(warnings)),
        allowed_actions=_actions(principal, t, anchor, replacements),
    )


async def _citizen_view(
    session: AsyncSession, principal: Principal, t: repo.TransferRow
) -> CitizenTransfer:
    outgoing = t.requested_by_subject == principal.subject
    async with session.begin():
        anchor = await repo.find_anchor(session, t.id)
        decision = await repo.find_decision(session, t.id)
        replacements = (
            await cert_repo.find_for_transfer(session, t.id) if t.status == "APPROVED" else []
        )
    return CitizenTransfer(
        id=t.id,
        transfer_ref=t.transfer_ref,
        parcel_ref=t.parcel_ref,
        direction="OUTGOING" if outgoing else "INCOMING",
        status=t.status,  # type: ignore[arg-type]
        status_label=service.citizen_status_label(t.status),
        version=t.version,
        # Each party sees the other only as a masked name.
        counterpart_masked_name=mask_name(t.to_display_name if outgoing else t.from_display_name),
        requested_at=t.requested_at,
        effective_date=t.effective_date,
        rejection_reason=decision.reason if decision and decision.decision == "REJECTED" else None,
        integrity_record_label=service.citizen_integrity_label(anchor),
        replacement_certificate_label=(
            service.citizen_certificate_label(replacements) if t.status == "APPROVED" else None
        ),
        can_cancel=outgoing and t.status == "SUBMITTED",
    )


# ---------------------------------------------------------------------------
# Citizen
# ---------------------------------------------------------------------------
@router.get(
    "/me/transfer-recipient-code",
    response_model=RecipientCodeResponse,
    summary="The caller's opaque transfer recipient code (share it out of band)",
    responses=_RESPONSES,
)
async def my_recipient_code(
    principal: CitizenRequester, session: SessionDependency
) -> RecipientCodeResponse:
    return RecipientCodeResponse(recipient_code=await service.my_recipient_code(session, principal))


@router.post(
    "/me/transfer-recipients/resolve",
    response_model=RecipientPreviewResponse,
    summary="Confirm a recipient code before submitting (masked name only; rate limited)",
    responses=_RESPONSES,
)
async def resolve_recipient(
    body: ResolveRecipientRequest, principal: CitizenRequester, session: SessionDependency
) -> RecipientPreviewResponse:
    preview = await service.resolve_recipient(session, principal, body.recipient_code)
    return RecipientPreviewResponse(
        recipient_code=preview.recipient_code, masked_name=preview.masked_name
    )


@router.get(
    "/me/parcels",
    response_model=HoldingList,
    summary="Parcels the caller currently owns, with transfer eligibility",
    responses=_RESPONSES,
)
async def my_parcels(principal: CitizenHolder, session: SessionDependency) -> HoldingList:
    items: list[Holding] = []
    async with session.begin():
        holdings = await repo.holdings_for_subject(session, principal.subject)
        profile = await repo.profile_by_subject(session, principal.subject)
        for h in holdings:
            ownership = await repo.parcel_ownership(session, h.parcel_id)
            assert ownership is not None
            active = await repo.find_active_for_parcel(session, h.parcel_id)
            problems = service.ownership_problems(ownership, profile.person_id if profile else None)
            if not problems:
                problems = await service.integrity_problems(session, ownership)
                problems += await service.certificate_problems(session, h.parcel_id)
            if active is not None:
                problems.append("transfer_already_pending")
            items.append(
                Holding(
                    parcel_id=h.parcel_id,
                    parcel_ref=h.parcel_ref,
                    district=h.district_name,
                    community=h.community_name,
                    area_sqm=h.area_sqm,
                    interest_type=h.interest_type,
                    share=_share(h.share_numerator, h.share_denominator),
                    owned_since=h.start_date,
                    ownership_source=h.source_event,
                    ownership_state_ref=h.ownership_state_ref,
                    integrity_record_label=anchoring.citizen_ledger_label(h.ledger_status),
                    can_request_transfer=not problems,
                    transfer_problems=sorted(set(problems)),
                    active_transfer=(
                        ActiveTransferSummary(
                            id=active.id,
                            transfer_ref=active.transfer_ref,
                            status=active.status,  # type: ignore[arg-type]
                            status_label=service.citizen_status_label(active.status),
                        )
                        if active is not None and active.requested_by_subject == principal.subject
                        else None
                    ),
                )
            )
    return HoldingList(items=items)


@router.post(
    "/me/transfers",
    response_model=CitizenTransfer,
    status_code=201,
    summary="Request a transfer of a parcel the caller currently owns. Idempotent.",
    responses=_RESPONSES,
)
async def create_transfer(
    body: CreateTransferRequest,
    principal: CitizenRequester,
    session: SessionDependency,
    settings: SettingsDependency,
    idempotency_key: IdempotencyKey = None,
) -> CitizenTransfer:
    result = await service.request_transfer(
        session,
        settings,
        principal,
        parcel_id=body.parcel_id,
        recipient_code=body.recipient_code,
        expected_ownership_state_ref=body.expected_ownership_state_ref,
        notes=body.notes,
        key=idempotency_key,
    )
    return await _citizen_view(session, principal, result.transfer)


@router.get(
    "/me/transfers",
    response_model=CitizenTransferList,
    summary="Transfers the caller requested, and approved transfers to the caller",
    responses=_RESPONSES,
)
async def my_transfers(
    principal: CitizenRequester, session: SessionDependency
) -> CitizenTransferList:
    async with session.begin():
        rows = await repo.list_for_subject(session, principal.subject)
    return CitizenTransferList(items=[await _citizen_view(session, principal, t) for t in rows])


@router.get(
    "/me/transfers/{transfer_id}",
    response_model=CitizenTransfer,
    summary="One of the caller's transfers",
    responses=_RESPONSES,
)
async def my_transfer(
    transfer_id: UUID, principal: CitizenRequester, session: SessionDependency
) -> CitizenTransfer:
    t = await service.citizen_transfer(session, principal, transfer_id)
    return await _citizen_view(session, principal, t)


@router.post(
    "/me/transfers/{transfer_id}/cancel",
    response_model=CitizenTransfer,
    summary="Cancel a submitted transfer before officer review",
    responses=_RESPONSES,
)
async def cancel_transfer(
    transfer_id: UUID,
    body: CancelTransferRequest,
    principal: CitizenRequester,
    session: SessionDependency,
) -> CitizenTransfer:
    t = await service.cancel_transfer(
        session, principal, transfer_id, expected_version=body.expected_version
    )
    return await _citizen_view(session, principal, t)


# ---------------------------------------------------------------------------
# Officer / administrator
# ---------------------------------------------------------------------------
@router.get(
    "/officer/transfers",
    response_model=TransferQueueResponse,
    summary="Ownership transfer queue",
    responses=_RESPONSES,
)
async def transfer_queue(
    principal: TransferViewer,
    session: SessionDependency,
    status: Annotated[list[str] | None, Query()] = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 25,
) -> TransferQueueResponse:
    allowed = {"SUBMITTED", "UNDER_REVIEW", "APPROVED", "REJECTED", "CANCELLED"}
    statuses = [s for s in (status or ["SUBMITTED", "UNDER_REVIEW"]) if s in allowed] or [
        "SUBMITTED",
        "UNDER_REVIEW",
    ]
    async with session.begin():
        rows, total = await repo.list_queue(
            session,
            statuses,
            page_size,
            (page - 1) * page_size,
            principal.authz.scope_for(Capability.TRANSFER_REVIEW, Capability.RECORD_VIEW_NATIONAL),
        )
        anchors = {t.id: await repo.find_anchor(session, t.id) for t in rows}
    return TransferQueueResponse(
        items=[_queue_item(t, anchors[t.id]) for t in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/officer/transfers/{transfer_id}",
    response_model=TransferDetail,
    summary="Transfer workspace: parcel, ownership history, certificates, integrity, ledger",
    responses=_RESPONSES,
)
async def transfer_detail(
    transfer_id: UUID, principal: TransferViewer, session: SessionDependency
) -> TransferDetail:
    return await _detail(session, principal, transfer_id)


@router.post(
    "/officer/transfers/{transfer_id}/start-review",
    response_model=TransferDetail,
    summary="Put a submitted transfer under review",
    responses=_RESPONSES,
)
async def start_review(
    transfer_id: UUID,
    body: StartTransferReviewRequest,
    principal: TransferReviewer,
    session: SessionDependency,
) -> TransferDetail:
    await service.start_review(
        session, principal, transfer_id, expected_version=body.expected_version
    )
    return await _detail(session, principal, transfer_id)


@router.post(
    "/officer/transfers/{transfer_id}/approve",
    response_model=TransferDecisionResultResponse,
    summary="Approve: transfer ownership atomically, supersede the certificate, queue the anchor",
    responses=_RESPONSES,
)
async def approve_transfer(
    transfer_id: UUID,
    body: ApproveTransferRequest,
    principal: TransferApprover,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
    storage: StorageDependency,
    idempotency_key: IdempotencyKey = None,
) -> TransferDecisionResultResponse:
    result = await service.approve_transfer(
        session,
        settings,
        gateway,
        storage,
        principal,
        transfer_id,
        expected_version=body.expected_version,
        approval_note=body.approval_note,
        internal_note=body.internal_note,
        key=idempotency_key,
        process_now=body.process_now,
    )
    return TransferDecisionResultResponse(
        transfer=await _detail(session, principal, transfer_id),
        replayed=result.replayed,
        process_detail=result.process_detail,
    )


@router.post(
    "/officer/transfers/{transfer_id}/reject",
    response_model=TransferDecisionResultResponse,
    summary="Reject a transfer (ownership is untouched)",
    responses=_RESPONSES,
)
async def reject_transfer(
    transfer_id: UUID,
    body: RejectTransferRequest,
    principal: TransferRejecter,
    session: SessionDependency,
    idempotency_key: IdempotencyKey = None,
) -> TransferDecisionResultResponse:
    result = await service.reject_transfer(
        session,
        principal,
        transfer_id,
        expected_version=body.expected_version,
        reason=body.reason,
        internal_note=body.internal_note,
        key=idempotency_key,
    )
    return TransferDecisionResultResponse(
        transfer=await _detail(session, principal, transfer_id),
        replayed=result.replayed,
        process_detail=None,
    )


@router.post(
    "/officer/transfers/{transfer_id}/ledger/retry",
    response_model=TransferDetail,
    summary="Re-queue a failed transfer anchor",
    responses=_RESPONSES,
)
async def retry_anchor(
    transfer_id: UUID,
    body: RetryTransferAnchorRequest,
    principal: TransferAnchorRetrier,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
) -> TransferDetail:
    await service.retry_anchor(session, principal, transfer_id)
    if body.process_now and settings.fabric_enabled:
        await service.process_now_for(session, settings, gateway, principal, transfer_id)
    return await _detail(session, principal, transfer_id)


@router.post(
    "/officer/transfers/{transfer_id}/verify",
    response_model=TransferVerificationResponse,
    summary="Rebuild the canonical transfer, hash it and compare with the ledger",
    responses=_RESPONSES,
)
async def verify_transfer(
    transfer_id: UUID,
    principal: TransferVerifier,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
) -> TransferVerificationResponse:
    r = await service.verify_transfer(
        session, settings, gateway, principal, transfer_id, record_audit=True
    )
    return TransferVerificationResponse(
        result=r.result,
        transfer_id=r.transfer_id,
        anchor_key=r.anchor_key,
        expected_payload_sha256=r.expected_payload_sha256,
        recomputed_payload_sha256=r.recomputed_payload_sha256,
        ledger_payload_sha256=r.ledger_payload_sha256,
        fabric_tx_id=r.fabric_tx_id,
        block_number=r.block_number,
        checks=r.checks,
        detail=r.detail,
        verified_at=r.verified_at,
    )


@router.post(
    "/officer/transfers/{transfer_id}/replacement-certificate",
    response_model=ReplacementCertificateResponse,
    summary="Issue (or continue) the replacement certificate after the transfer verifies MATCH",
    responses=_RESPONSES,
)
async def replacement_certificate(
    transfer_id: UUID,
    body: ReplacementCertificateRequest,
    principal: ReplacementIssuer,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
    storage: StorageDependency,
    idempotency_key: IdempotencyKey = None,
) -> ReplacementCertificateResponse:
    try:
        result = await service.complete_transfer(
            session,
            settings,
            gateway,
            storage,
            principal,
            transfer_id,
            key=idempotency_key,
            process_now=body.process_now,
        )
    except DomainError as exc:
        await audit.record_outside(
            session,
            principal,
            "TRANSFER_REPLACEMENT_CERTIFICATE_REQUESTED",
            audit.outcome_for(exc),
            "OWNERSHIP_TRANSFER",
            transfer_id,
            None,
            {"code": exc.code},
        )
        raise
    certificate = None
    if result.certificate is not None:
        async with session.begin():
            issue = await cert_repo.find_ledger_event(session, result.certificate.id, "ISSUE")
        certificate = certificate_summary(result.certificate, issue)
    return ReplacementCertificateResponse(status=result.status, certificate=certificate)


@router.get(
    "/parcels/{parcel_id}/transfers",
    response_model=ParcelTransfersResponse,
    summary="Transfers and full ownership chronology of a parcel (officer/administrator)",
    responses=_RESPONSES,
)
async def parcel_transfers(
    parcel_id: UUID, _principal: ParcelTransferViewer, session: SessionDependency
) -> ParcelTransfersResponse:
    async with session.begin():
        ownership = await repo.parcel_ownership(session, parcel_id)
        if ownership is None:
            raise service.TransferError("parcel_not_found", "No such parcel.", http_status=404)
        rows = await repo.list_for_parcel(session, parcel_id)
        anchors = {t.id: await repo.find_anchor(session, t.id) for t in rows}
        history = await repo.ownership_chronology(session, parcel_id)
    return ParcelTransfersResponse(
        parcel_id=parcel_id,
        parcel_ref=ownership.parcel_ref,
        current_ownership_state_ref=ownership.current_state_ref,
        transfers=[_queue_item(t, anchors[t.id]) for t in rows],
        ownership_history=[_interest(i) for i in history],
    )
