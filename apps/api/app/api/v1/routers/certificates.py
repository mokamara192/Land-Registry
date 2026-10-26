"""PR1-M8 prototype certificate routes (officer, administrator and citizen).

Every route has a server-side capability guard; officer guards audit denials.
Citizens see only certificates that represent their own current or past
interest (object-level check), and never ledger diagnostics. Public
verification lives in `public.py`. Ownership transfer (M9) lives in
`transfers.py`; nothing here transfers ownership.
"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routers.officer import officer_capability
from app.blockchain.gateway import BlockchainGateway, get_gateway
from app.core.config import Settings, get_settings
from app.core.security import Principal, require_capability
from app.db.session import get_session
from app.repositories import certificates as repo
from app.schemas.certificates import (
    AttemptResponse,
    CertificateCountsResponse,
    CertificateDetail,
    CertificateSummary,
    CertificateVerificationResponse,
    CitizenCertificate,
    CitizenCertificateList,
    CommitmentResponse,
    DownloadLinkResponse,
    EligibilityResponse,
    HistoryEventResponse,
    IssueCertificateRequest,
    IssueCertificateResponse,
    ParcelCertificatesResponse,
    RetryCommitmentRequest,
    RevokeCertificateRequest,
    RevokeCertificateResponse,
)
from app.services import audit
from app.services import certificates as service
from app.services.authorization import Capability
from app.services.certificate_render import qr_data_uri
from app.services.storage import ObjectStorageService, get_object_storage

router = APIRouter(prefix="/api/v1", tags=["certificates"])

SessionDependency = Annotated[AsyncSession, Depends(get_session)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]


def gateway_dependency(settings: SettingsDependency) -> BlockchainGateway:
    return get_gateway(settings)


def storage_dependency() -> ObjectStorageService:
    return get_object_storage()


GatewayDependency = Annotated[BlockchainGateway, Depends(gateway_dependency)]
StorageDependency = Annotated[ObjectStorageService, Depends(storage_dependency)]

CertificateViewer = Annotated[
    Principal,
    Depends(officer_capability("CERTIFICATE_VIEWED", "CERTIFICATE", Capability.CERTIFICATE_VIEW)),
]
ParcelCertificateViewer = Annotated[
    Principal,
    Depends(officer_capability("CERTIFICATE_VIEWED", "PARCEL", Capability.CERTIFICATE_VIEW)),
]
CertificateIssuer = Annotated[
    Principal,
    Depends(
        officer_capability("CERTIFICATE_ISSUE_REQUESTED", "PARCEL", Capability.CERTIFICATE_ISSUE)
    ),
]
CertificateRevoker = Annotated[
    Principal,
    Depends(
        officer_capability("CERTIFICATE_REVOKED", "CERTIFICATE", Capability.CERTIFICATE_REVOKE)
    ),
]
CommitmentRetrier = Annotated[
    Principal,
    Depends(
        officer_capability(
            "CERTIFICATE_ANCHOR_RETRY_REQUESTED",
            "CERTIFICATE",
            Capability.CERTIFICATE_ISSUE,
            Capability.CERTIFICATE_REVOKE,
        )
    ),
]
CitizenOwner = Annotated[
    Principal, Depends(require_capability(Capability.CERTIFICATE_VIEW_OWN.value))
]

_RESPONSES: dict[int | str, dict[str, str]] = {
    401: {"description": "Not authenticated."},
    403: {"description": "Capability missing."},
    404: {"description": "No such parcel or certificate."},
    409: {"description": "Not eligible, already revoked, or invalid lifecycle state."},
    422: {"description": "Missing Idempotency-Key, reason or invalid input."},
}


# ---------------------------------------------------------------------------
# Mapping
# ---------------------------------------------------------------------------
def _held(principal: Principal) -> set[str]:
    return set(principal.permissions)


def _summary(c: repo.CertificateRow, issue: repo.LedgerEventRow | None) -> CertificateSummary:
    return CertificateSummary(
        id=c.id,
        certificate_number=c.certificate_number,
        status=c.status,  # type: ignore[arg-type]
        parcel_id=c.parcel_id,
        parcel_ref=c.parcel_ref,
        template_version=c.template_version,
        generated_at=c.generated_at,
        issued_at=c.issued_at,
        revoked_at=c.revoked_at,
        pdf_sha256=c.pdf_sha256,
        issue_tx_id=issue.fabric_tx_id if issue else None,
    )


def _commitment(e: repo.LedgerEventRow) -> CommitmentResponse:
    return CommitmentResponse(
        kind=e.event_kind,  # type: ignore[arg-type]
        ledger_key=e.ledger_key,
        status=e.status,  # type: ignore[arg-type]
        chaincode_function=e.chaincode_function,
        channel=e.channel_name,
        chaincode=e.chaincode_name,
        fabric_tx_id=e.fabric_tx_id,
        block_number=e.block_number,
        ledger_tx_timestamp=e.ledger_tx_timestamp,
        submitted_at=e.submitted_at,
        confirmed_at=e.confirmed_at,
        attempt_count=e.attempt_count,
        next_attempt_at=e.next_attempt_at if e.status == "FAILED_RETRYABLE" else None,
        last_error_class=e.last_error_class,
        ledger_input=e.ledger_input_dict,
    )


def _actions(
    principal: Principal, c: repo.CertificateRow, events: list[repo.LedgerEventRow]
) -> list[str]:
    held = _held(principal)
    by_kind = {e.event_kind: e for e in events}
    actions: list[str] = []
    if Capability.CERTIFICATE_VIEW.value in held and c.pdf_sha256 is not None:
        actions.append("DOWNLOAD")
    if Capability.CERTIFICATE_VIEW.value in held and c.status in (
        "ISSUED",
        "REVOKED",
        "SUPERSEDED",
    ):
        actions.append("VERIFY")
    if Capability.CERTIFICATE_REVOKE.value in held and c.status == "ISSUED":
        actions.append("REVOKE")
    issue = by_kind.get("ISSUE")
    if (
        Capability.CERTIFICATE_ISSUE.value in held
        and issue is not None
        and issue.status in ("FAILED_RETRYABLE", "FAILED_PERMANENT")
        and c.status == "PENDING_ANCHOR"
    ):
        actions.append("RETRY_ISSUE")
    revoke = by_kind.get("REVOKE")
    if (
        Capability.CERTIFICATE_REVOKE.value in held
        and revoke is not None
        and revoke.status in ("FAILED_RETRYABLE", "FAILED_PERMANENT")
    ):
        actions.append("RETRY_REVOKE")
    return actions


async def _detail(
    session: AsyncSession, settings: Settings, principal: Principal, certificate_id: UUID
) -> CertificateDetail:
    async with session.begin():
        c = await repo.get_certificate(session, certificate_id)
        if c is None:
            raise service.CertificateError(
                "certificate_not_found", "No such certificate.", http_status=404
            )
        events = await repo.list_ledger_events(session, c.id)
        attempts = [a for e in events for a in await repo.list_attempts(session, e.id)]
        history = await repo.list_history(session, c.id)
    issue = next((e for e in events if e.event_kind == "ISSUE"), None)
    summary = _summary(c, issue)
    url = service.verification_url(settings, c.public_verification_id)
    return CertificateDetail(
        **summary.model_dump(),
        public_verification_id=c.public_verification_id,
        verification_url=url,
        certificate_schema=c.certificate_schema,
        snapshot_schema=c.snapshot_schema,
        issuance_context=c.issuance_context,
        snapshot_sha256=c.snapshot_sha256,
        snapshot=c.snapshot,
        pdf_size_bytes=c.pdf_size_bytes,
        revocation_reason_code=c.revocation_reason_code,
        revocation_reason=c.revocation_reason,
        revoked_by_subject=c.revoked_by_subject,
        superseded_at=c.superseded_at,
        superseded_by_certificate_id=c.superseded_by_certificate_id,
        supersedes_certificate_id=c.supersedes_certificate_id,
        transfer_id=c.transfer_id,
        failed_at=c.failed_at,
        failure_class=c.failure_class,
        requested_by_subject=c.requested_by_subject,
        qr_svg_data_uri=qr_data_uri(c.snapshot["verificationUrl"]),
        commitments=[_commitment(e) for e in events],
        attempts=[
            AttemptResponse(**{k: getattr(a, k) for k in AttemptResponse.model_fields})
            for a in attempts
        ],
        history=[
            HistoryEventResponse(
                event_type=h.event_type,
                occurred_at=h.occurred_at,
                actor_subject=h.actor_subject,
                details=h.details,
            )
            for h in history
        ],
        allowed_actions=_actions(principal, c, events),
    )


async def _audited_failure(
    session: AsyncSession,
    principal: Principal,
    action: str,
    resource_type: str,
    resource_id: UUID,
    exc: Any,
) -> None:
    await audit.record_outside(
        session,
        principal,
        action,
        audit.outcome_for(exc),
        resource_type,
        resource_id,
        None,
        {"code": exc.code},
    )


# ---------------------------------------------------------------------------
# Officer / administrator
# ---------------------------------------------------------------------------
@router.get(
    "/parcels/{parcel_id}/certificates",
    response_model=ParcelCertificatesResponse,
    summary="Certificate eligibility and certificates of a registered parcel",
    responses=_RESPONSES,
)
async def parcel_certificates(
    parcel_id: UUID,
    principal: ParcelCertificateViewer,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
) -> ParcelCertificatesResponse:
    eligibility = await service.check_eligibility(session, settings, gateway, principal, parcel_id)
    async with session.begin():
        rows = await repo.list_for_parcel(session, parcel_id)
        issues = {r.id: await repo.find_ledger_event(session, r.id, "ISSUE") for r in rows}
    summaries = [_summary(r, issues[r.id]) for r in rows]
    current = next((s for s in summaries if s.status in repo.LIVE_STATUSES), None)
    actions = []
    if eligibility.eligible and Capability.CERTIFICATE_ISSUE.value in _held(principal):
        actions.append("ISSUE_CERTIFICATE")
    return ParcelCertificatesResponse(
        parcel_id=parcel_id,
        parcel_ref=eligibility.parcel_ref,
        eligibility=EligibilityResponse(
            eligible=eligibility.eligible,
            problems=list(eligibility.problems),
            registration_ledger_status=eligibility.registration_ledger_status,
            registration_verification=eligibility.registration_verification,
        ),
        current=current,
        certificates=summaries,
        allowed_actions=actions,
    )


@router.post(
    "/parcels/{parcel_id}/certificates",
    response_model=IssueCertificateResponse,
    summary="Issue the prototype certificate of an anchored registration. Idempotent.",
    responses=_RESPONSES,
)
async def issue_certificate(
    parcel_id: UUID,
    body: IssueCertificateRequest,
    principal: CertificateIssuer,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
    storage: StorageDependency,
    idempotency_key: IdempotencyKey = None,
) -> IssueCertificateResponse:
    try:
        result = await service.issue_certificate(
            session,
            settings,
            gateway,
            storage,
            principal,
            parcel_id,
            key=idempotency_key,
            process_now=body.process_now,
        )
    except service.CertificateError as exc:
        await _audited_failure(
            session, principal, "CERTIFICATE_ISSUE_REQUESTED", "PARCEL", parcel_id, exc
        )
        raise
    return IssueCertificateResponse(
        certificate=await _detail(session, settings, principal, result.certificate.id),
        created=result.created,
        replayed=result.replayed,
        processed=result.processed,
        process_detail=result.process_detail,
    )


@router.get(
    "/certificates/{certificate_id}",
    response_model=CertificateDetail,
    summary="Officer/administrator view of a certificate, its ledger commitments and history",
    responses=_RESPONSES,
)
async def certificate_detail(
    certificate_id: UUID,
    principal: CertificateViewer,
    session: SessionDependency,
    settings: SettingsDependency,
) -> CertificateDetail:
    return await _detail(session, settings, principal, certificate_id)


@router.get(
    "/certificates/{certificate_id}/pdf",
    summary="The exact issued PDF bytes (served only if they still match the recorded SHA-256)",
    responses={**_RESPONSES, 200: {"content": {"application/pdf": {}}}},
    response_class=Response,
)
async def certificate_pdf(
    certificate_id: UUID,
    principal: CertificateViewer,
    session: SessionDependency,
    storage: StorageDependency,
) -> Response:
    async with session.begin():
        c = await repo.get_certificate(session, certificate_id)
    if c is None:
        raise service.CertificateError(
            "certificate_not_found", "No such certificate.", http_status=404
        )
    data = await service.read_verified_pdf(session, storage, principal, c)
    async with session.begin():
        await audit.record(
            session,
            principal,
            "CERTIFICATE_DOWNLOADED",
            "SUCCESS",
            "CERTIFICATE",
            c.id,
            c.registration_application_id,
            {"pdfSha256": c.pdf_sha256},
        )
    return _pdf_response(c, data)


def _pdf_response(c: repo.CertificateRow, data: bytes) -> Response:
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{c.certificate_number}.pdf"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Certificate-Sha256": c.pdf_sha256 or "",
        },
    )


@router.post(
    "/certificates/{certificate_id}/verify",
    response_model=CertificateVerificationResponse,
    summary="Compare snapshot, stored PDF, ledger commitment and registration anchor",
    responses=_RESPONSES,
)
async def verify_certificate(
    certificate_id: UUID,
    principal: CertificateViewer,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
    storage: StorageDependency,
) -> CertificateVerificationResponse:
    async with session.begin():
        c = await repo.get_certificate(session, certificate_id)
    if c is None:
        raise service.CertificateError(
            "certificate_not_found", "No such certificate.", http_status=404
        )
    v = await service.verify_certificate(
        session, settings, gateway, storage, c, principal=principal, record_audit=True
    )
    return CertificateVerificationResponse(
        result=v.result,
        public_status=v.public_status,
        certificate_id=c.id,
        certificate_number=c.certificate_number,
        certificate_status=c.status,  # type: ignore[arg-type]
        checks=v.checks,
        registration_verification=v.registration_result,
        expected_pdf_sha256=c.pdf_sha256,
        ledger_pdf_sha256=v.ledger_pdf_sha256,
        issue_tx_id=v.issue_tx_id,
        detail=v.detail,
        verified_at=v.verified_at,
    )


@router.post(
    "/certificates/{certificate_id}/revoke",
    response_model=RevokeCertificateResponse,
    summary="Revoke an issued certificate (administrator). Appends a ledger revocation event.",
    responses=_RESPONSES,
)
async def revoke_certificate(
    certificate_id: UUID,
    body: RevokeCertificateRequest,
    principal: CertificateRevoker,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
    idempotency_key: IdempotencyKey = None,
) -> RevokeCertificateResponse:
    try:
        certificate, replayed, detail = await service.revoke_certificate(
            session,
            settings,
            gateway,
            principal,
            certificate_id,
            reason_code=body.reason_code,
            reason=body.reason,
            key=idempotency_key,
            process_now=body.process_now,
        )
    except service.CertificateError as exc:
        await _audited_failure(
            session, principal, "CERTIFICATE_REVOKED", "CERTIFICATE", certificate_id, exc
        )
        raise
    return RevokeCertificateResponse(
        certificate=await _detail(session, settings, principal, certificate.id),
        replayed=replayed,
        process_detail=detail,
    )


@router.post(
    "/certificates/{certificate_id}/ledger/retry",
    response_model=CertificateDetail,
    summary="Re-queue a failed certificate ledger commitment",
    responses=_RESPONSES,
)
async def retry_commitment(
    certificate_id: UUID,
    body: RetryCommitmentRequest,
    principal: CommitmentRetrier,
    session: SessionDependency,
    settings: SettingsDependency,
    gateway: GatewayDependency,
) -> CertificateDetail:
    needed = Capability.CERTIFICATE_ISSUE if body.kind == "ISSUE" else Capability.CERTIFICATE_REVOKE
    if needed.value not in _held(principal):
        exc = service.CertificateError(
            "forbidden", "Your role does not permit this action.", http_status=403
        )
        await _audited_failure(
            session,
            principal,
            "CERTIFICATE_ANCHOR_RETRY_REQUESTED",
            "CERTIFICATE",
            certificate_id,
            exc,
        )
        raise exc
    try:
        await service.retry_commitment(session, principal, certificate_id, body.kind)
    except service.CertificateError as exc:
        await _audited_failure(
            session,
            principal,
            "CERTIFICATE_ANCHOR_RETRY_REQUESTED",
            "CERTIFICATE",
            certificate_id,
            exc,
        )
        raise
    if body.process_now and settings.fabric_enabled:
        await service.process_now_for(
            session, settings, gateway, principal, certificate_id, body.kind
        )
    return await _detail(session, settings, principal, certificate_id)


@router.get(
    "/certificates",
    response_model=CertificateCountsResponse,
    summary="Certificate counts by lifecycle status (officer/administrator)",
    responses=_RESPONSES,
)
async def certificate_counts(
    principal: CertificateViewer, session: SessionDependency
) -> CertificateCountsResponse:
    async with session.begin():
        # PR2-M1: counts only the caller's jurisdiction.
        counts = await repo.status_counts(
            session, principal.authz.scope_for(Capability.CERTIFICATE_VIEW)
        )
    return CertificateCountsResponse(counts=counts)


# ---------------------------------------------------------------------------
# Citizen (owner of record)
# ---------------------------------------------------------------------------
_CITIZEN_LABELS = {
    "ISSUED": "Issued - verifiable",
    "REVOKED": "Revoked - no longer valid",
    "SUPERSEDED": "Superseded by a newer certificate",
}


def _citizen(
    settings: Settings, c: repo.CertificateRow, issue: repo.LedgerEventRow | None
) -> CitizenCertificate:
    return CitizenCertificate(
        id=c.id,
        certificate_number=c.certificate_number,
        parcel_ref=c.parcel_ref,
        status=c.status,  # type: ignore[arg-type]
        status_label=_CITIZEN_LABELS.get(c.status, "Not yet issued"),
        certificate_date=c.generated_at.date(),
        issued_at=c.issued_at,
        revoked_at=c.revoked_at,
        verification_url=service.verification_url(settings, c.public_verification_id),
        integrity_record_label=(
            "Integrity record created"
            if issue is not None and issue.status == "ANCHORED"
            else "Integrity record in progress"
        ),
    )


async def _owned(
    session: AsyncSession, principal: Principal, certificate_id: UUID
) -> repo.CertificateRow:
    async with session.begin():
        c = await repo.get_certificate(session, certificate_id)
        # PR1-M9: the certificate must represent the caller's OWN (current or past)
        # interest, so a new owner never reads the previous owner's certificate.
        owned = (
            c is not None
            and c.status in ("ISSUED", "REVOKED", "SUPERSEDED")
            and await repo.subject_holds_certificate(session, principal.subject, c.id)
        )
    if not owned or c is None:
        # 404, not 403: another citizen's certificate id is not confirmed to exist.
        await audit.record_outside(
            session,
            principal,
            "CERTIFICATE_ACCESS_DENIED",
            "DENIED",
            "CERTIFICATE",
            certificate_id,
            None,
            {"scope": "owner"},
        )
        raise service.CertificateError(
            "certificate_not_found", "No such certificate.", http_status=404
        )
    return c


@router.get(
    "/me/certificates",
    response_model=CitizenCertificateList,
    summary="Prototype certificates of the caller's own current or past interests",
    responses=_RESPONSES,
)
async def my_certificates(
    principal: CitizenOwner, session: SessionDependency, settings: SettingsDependency
) -> CitizenCertificateList:
    async with session.begin():
        rows = await repo.list_owned_by_subject(session, principal.subject)
        issues = {r.id: await repo.find_ledger_event(session, r.id, "ISSUE") for r in rows}
    return CitizenCertificateList(items=[_citizen(settings, r, issues[r.id]) for r in rows])


@router.get(
    "/me/certificates/{certificate_id}/pdf",
    summary="The owner's certificate PDF (bearer token)",
    responses={**_RESPONSES, 200: {"content": {"application/pdf": {}}}},
    response_class=Response,
)
async def my_certificate_pdf(
    certificate_id: UUID,
    principal: CitizenOwner,
    session: SessionDependency,
    storage: StorageDependency,
) -> Response:
    c = await _owned(session, principal, certificate_id)
    data = await service.read_verified_pdf(session, storage, principal, c)
    async with session.begin():
        await audit.record(
            session,
            principal,
            "CERTIFICATE_DOWNLOADED",
            "SUCCESS",
            "CERTIFICATE",
            c.id,
            c.registration_application_id,
            {"scope": "owner"},
        )
    return _pdf_response(c, data)


@router.post(
    "/me/certificates/{certificate_id}/download-link",
    response_model=DownloadLinkResponse,
    summary="A 2-minute signed link to the owner's PDF (for clients that cannot send a bearer token)",
    responses=_RESPONSES,
)
async def my_certificate_link(
    certificate_id: UUID, principal: CitizenOwner, session: SessionDependency
) -> DownloadLinkResponse:
    c = await _owned(session, principal, certificate_id)
    token, ttl = service.issue_download_token(c.id, principal.subject)
    async with session.begin():
        await audit.record(
            session,
            principal,
            "CERTIFICATE_DOWNLOAD_LINK_ISSUED",
            "SUCCESS",
            "CERTIFICATE",
            c.id,
            c.registration_application_id,
            {"ttlSeconds": ttl},
        )
    return DownloadLinkResponse(
        path=f"/api/v1/certificate-downloads/{token}", expires_in_seconds=ttl
    )


@router.get(
    "/certificate-downloads/{token}",
    summary="Redeem a signed download link (no bearer token; expires after 2 minutes)",
    responses={
        404: {"description": "Invalid or expired link."},
        200: {"content": {"application/pdf": {}}},
    },
    response_class=Response,
)
async def redeem_download(
    token: str, session: SessionDependency, storage: StorageDependency
) -> Response:
    certificate_id = service.redeem_download_token(token[:512])
    async with session.begin():
        c = await repo.get_certificate(session, certificate_id)
    if c is None or c.status not in ("ISSUED", "REVOKED", "SUPERSEDED"):
        raise service.CertificateError(
            "download_link_invalid",
            "This download link is invalid or has expired.",
            http_status=404,
        )
    data = await service.read_verified_pdf(session, storage, service.anchoring.SYSTEM_WORKER, c)
    return _pdf_response(c, data)
