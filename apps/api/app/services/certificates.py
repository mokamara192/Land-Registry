"""Prototype certificate issuance, ledger anchoring, revocation and verification (PR1-M8).

PROTOTYPE - NOT A LEGALLY BINDING LAND TITLE. Specifications:
``docs/prototype/PR1-M8-WORKFLOW.md`` and ``docs/prototype/CERTIFICATE-SPECIFICATION.md``.

Issuance sequence (ADR-0016):

    registration anchor ANCHORED and verifying MATCH
    -> immutable snapshot (PREPARING)
    -> PDF rendered from the snapshot, SHA-256 of the exact bytes
    -> private object storage, HEAD/size/hash verified
    -> PENDING_ANCHOR + ISSUE ledger commitment (PENDING)
    -> reconcile-first delivery to Fabric (worker or inline)
    -> ledger commit confirmed -> ISSUED (publicly verifiable)

The ledger delivery reuses the M7 reliability model: work is claimed from
PostgreSQL with ``FOR UPDATE SKIP LOCKED`` and a lease, every attempt asks the
ledger first, and no database transaction is held across a ledger call. A lost
response or a crash after commit is resolved by reconciliation, never by a
second logical submission.

Nothing here transfers ownership or closes or creates an ownership interest.
PR1-M9 (``app.services.transfers``) reuses this pipeline unchanged for the
replacement certificate after an approved, anchored, verified transfer: the
same snapshot -> PDF -> SHA-256 -> private storage -> ISSUE commitment ->
ISSUED sequence, with issuance context ``TRANSFER`` (``ReplacementContext``).
When a replacement becomes ISSUED, the superseded certificate gains its
successor link here, in the same transaction.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.blockchain import certificate_canonical as cc
from app.blockchain.canonical import CanonicalizationError, canonical_json, sha256_hex
from app.blockchain.gateway import (
    BlockchainGateway,
    GatewayError,
    LedgerCertificate,
    LedgerCertificateRecord,
)
from app.core.config import Settings
from app.core.errors import DomainError
from app.core.logging import correlation_id_var, get_logger
from app.core.security import Principal
from app.repositories import anchoring as anchor_repo
from app.repositories import certificates as repo
from app.repositories import transfers as transfer_repo
from app.services import anchoring, audit
from app.services.certificate_render import RenderError, render_pdf
from app.services.storage import (
    ObjectNotFoundError,
    ObjectStorageService,
    StorageBucket,
    build_object_key,
)
from app.services.storage import sha256_hex as bytes_sha256

logger = get_logger(__name__)

MAX_IDEMPOTENCY_KEY_LENGTH = 200
MAX_REASON = 2000
FUNCTION_RECONCILE = "GetCertificate"
FUNCTION_BY_KIND = {"ISSUE": "IssueCertificate", "REVOKE": "RevokeCertificate"}
FIELDS_BY_KIND = {"ISSUE": cc.ISSUE_INPUT_FIELDS, "REVOKE": cc.REVOKE_INPUT_FIELDS}
#: A ledger refusal of these classes cannot succeed on retry: the certificate fails.
UNRECOVERABLE_ISSUE_CLASSES = frozenset(
    {"ANCHOR_CONFLICT", "SNAPSHOT_INVALID", "CHAINCODE_VALIDATION"}
)
DOWNLOAD_TOKEN_TTL_SECONDS = 120

InternalResult = Literal[
    "MATCH",
    "MISMATCH",
    "NOT_ANCHORED",
    "ANCHOR_NOT_FOUND",
    "LEDGER_UNAVAILABLE",
    "ARTEFACT_UNAVAILABLE",
    "REVOKED",
    "SUPERSEDED",
]
PublicStatus = Literal["VALID", "INVALID", "REVOKED", "SUPERSEDED", "UNAVAILABLE"]


class CertificateError(DomainError):
    code = "certificate_error"
    http_status = status.HTTP_409_CONFLICT

    def __init__(self, code: str, message: str, *, http_status: int = 409, **details: Any) -> None:
        self.code = code
        self.http_status = http_status
        super().__init__(message, details=details or None)


def _now() -> datetime:
    return datetime.now(UTC)


def _require_key(key: str | None) -> str:
    if key is None or not key.strip() or len(key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise CertificateError(
            "idempotency_key_required", "A valid Idempotency-Key is required.", http_status=422
        )
    return key.strip()


def _fingerprint(value: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def verification_url(settings: Settings, public_id: str) -> str:
    return f"{settings.public_verification_base_url.rstrip('/')}/verify/{public_id}"


def _actor_for(worker_id: str) -> Principal:
    if worker_id.startswith("worker:"):
        return anchoring.SYSTEM_WORKER
    subject = worker_id.removeprefix("user:")
    return Principal(
        subject=subject, username=subject, email=None, roles=frozenset(), client_id="sl-dlrbvp-api"
    )


@dataclass(frozen=True, slots=True)
class ReplacementContext:
    """PR1-M9: the approved, anchored transfer a replacement certificate follows."""

    transfer_id: UUID
    transfer_ref: str
    transfer_anchor_key: str
    ownership_state_ref: str
    effective_date: date
    approved_at: datetime
    supersedes_certificate_id: UUID | None
    previous_certificate_number: str | None


# ---------------------------------------------------------------------------
# Eligibility
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Eligibility:
    parcel_id: UUID
    parcel_ref: str
    eligible: bool
    problems: tuple[str, ...]
    registration_ledger_status: str
    registration_verification: str | None
    live: repo.CertificateRow | None


def _static_problems(
    source: repo.CertificateSource, live: repo.CertificateRow | None, revocation_pending: bool
) -> list[str]:
    """Preconditions that need no ledger call.

    For a replacement certificate (PR1-M9) the caller passes a source whose
    ``owners`` are the interest the transfer opened, so ``ownership_changed``
    then means "the transferee is no longer the current owner".
    """
    problems: list[str] = []
    if source.parcel_status != "REGISTERED" or source.registered_at is None:
        problems.append("parcel_not_registered")
    if source.registration_decision_id is None:
        problems.append("registration_decision_missing")
    if not source.owners:
        problems.append("ownership_missing")
    elif not all(o.is_current for o in source.owners):
        problems.append("ownership_changed")
    if source.anchor_status != "ANCHORED" or source.ledger_status != "ANCHORED":
        problems.append("registration_not_anchored")
    if live is not None:
        problems.append("certificate_already_exists")
    if revocation_pending:
        problems.append("revocation_pending_on_ledger")
    return problems


async def check_eligibility(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    principal: Principal,
    parcel_id: UUID,
    *,
    verify_registration: bool = True,
) -> Eligibility:
    """Every M8 issuance precondition, including a live registration MATCH."""
    async with session.begin():
        source = await repo.certificate_source(session, parcel_id)
        if source is None:
            raise CertificateError("parcel_not_found", "No such parcel.", http_status=404)
        live = await repo.find_live_certificate(session, parcel_id)
        revocation_pending = await repo.pending_revocation_for_parcel(session, parcel_id)
    problems = _static_problems(source, live, revocation_pending)
    verification: str | None = None
    if verify_registration and not problems:
        report = await anchoring.verify_parcel(
            session, settings, gateway, principal, parcel_id, record_audit=False
        )
        verification = report.result
        if report.result != "MATCH":
            problems.append(f"registration_verification_{report.result.lower()}")
    return Eligibility(
        parcel_id=parcel_id,
        parcel_ref=source.parcel_ref,
        eligible=not problems,
        problems=tuple(problems),
        registration_ledger_status=source.ledger_status,
        registration_verification=verification,
        live=live,
    )


# ---------------------------------------------------------------------------
# Issuance
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class IssueResult:
    certificate: repo.CertificateRow
    created: bool
    replayed: bool
    processed: bool
    process_detail: str | None


def _facts(
    settings: Settings,
    source: repo.CertificateSource,
    *,
    certificate_id: UUID,
    number: str,
    public_id: str,
    generated_at: datetime,
    replacement: ReplacementContext | None = None,
) -> cc.CertificateFacts:
    assert source.registered_at is not None and source.registration_date is not None
    assert source.registration_decision_id is not None and source.anchor_key is not None
    assert source.anchor_payload_sha256 is not None and source.anchor_tx_id is not None
    assert source.ownership_state_ref is not None and source.application_reference is not None
    return cc.CertificateFacts(
        certificate_id=certificate_id,
        certificate_number=number,
        public_verification_id=public_id,
        verification_url=verification_url(settings, public_id),
        issuing_authority=settings.certificate_issuing_authority,
        issuance_context=(
            cc.ISSUANCE_TRANSFER if replacement is not None else cc.ISSUANCE_INITIAL_REGISTRATION
        ),
        parcel_id=source.parcel_id,
        parcel_ref=source.parcel_ref,
        district_code=source.district_code,
        district_name=source.district_name,
        community_name=source.community_name,
        area_sqm=source.area_sqm,
        measurement_srid=source.measurement_srid,
        land_use=source.land_use,
        tenure_type=source.tenure_type,
        registered_at=source.registered_at,
        registration_date=source.registration_date,
        registration_decision_id=source.registration_decision_id,
        registration_application_ref=source.application_reference,
        registration_anchor_key=source.anchor_key,
        registration_payload_hash=source.anchor_payload_sha256,
        registration_anchor_tx_id=source.anchor_tx_id,
        ownership_state_ref=(
            replacement.ownership_state_ref
            if replacement is not None
            else source.ownership_state_ref
        ),
        owners=tuple(
            cc.OwnerFacts(
                display_name=o.display_name,
                party_type=o.party_type,
                interest_type=o.interest_type,
                share_numerator=o.share_numerator,
                share_denominator=o.share_denominator,
            )
            for o in source.owners
        ),
        generated_at=generated_at,
        transfer=(
            cc.TransferCertificateFacts(
                transfer_id=replacement.transfer_id,
                transfer_ref=replacement.transfer_ref,
                transfer_anchor_key=replacement.transfer_anchor_key,
                effective_date=replacement.effective_date,
                approved_at=replacement.approved_at,
                previous_certificate_number=replacement.previous_certificate_number,
            )
            if replacement is not None
            else None
        ),
    )


async def replacement_problems(session: AsyncSession, replacement: ReplacementContext) -> list[str]:
    """PR1-M9 preconditions re-read under the caller's transaction (no ledger call)."""
    problems: list[str] = []
    transfer = await transfer_repo.get_transfer(session, replacement.transfer_id)
    anchor = await transfer_repo.find_anchor(session, replacement.transfer_id)
    if transfer is None or transfer.status != "APPROVED":
        problems.append("transfer_not_approved")
    if anchor is None or anchor.status != "ANCHORED":
        problems.append("transfer_not_anchored")
    return problems


async def _prepare(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    parcel_id: UUID,
    key: str,
    fingerprint: str,
    replacement: ReplacementContext | None = None,
) -> tuple[repo.CertificateRow, bool]:
    """Create the PREPARING snapshot under the parcel lock. Returns (row, created)."""
    async with session.begin():
        if not await repo.lock_parcel(session, parcel_id):
            raise CertificateError("parcel_not_found", "No such parcel.", http_status=404)
        by_key = await repo.find_by_idempotency_key(session, parcel_id, key)
        if by_key is not None:
            return by_key, False
        live = await repo.find_live_certificate(session, parcel_id)
        if live is not None:
            return live, False
        source = await repo.certificate_source(session, parcel_id)
        assert source is not None
        if replacement is not None:
            source = replace(
                source, owners=await repo.transfer_owners(session, replacement.transfer_id)
            )
        problems = _static_problems(
            source, None, await repo.pending_revocation_for_parcel(session, parcel_id)
        )
        if replacement is not None:
            problems += await replacement_problems(session, replacement)
        if problems:
            raise CertificateError(
                "certificate_not_eligible",
                "The parcel does not meet the certificate issuance preconditions.",
                problems=problems,
            )
        assert source.anchor_id is not None and source.registration_application_id is not None
        for _ in range(5):
            certificate_id = uuid.uuid4()
            generated_at = _now()
            number = cc.new_certificate_number(generated_at.year)
            public_id = cc.new_public_verification_id()
            try:
                document = cc.build_snapshot(
                    _facts(
                        settings,
                        source,
                        certificate_id=certificate_id,
                        number=number,
                        public_id=public_id,
                        generated_at=generated_at,
                        replacement=replacement,
                    )
                )
            except CanonicalizationError as exc:
                raise CertificateError(
                    "certificate_snapshot_invalid",
                    "The registration cannot be represented as a certificate snapshot.",
                    http_status=422,
                ) from exc
            inserted = await repo.insert_certificate(
                session,
                id=certificate_id,
                number=number,
                public_id=public_id,
                certificate_schema=cc.CERTIFICATE_SCHEMA,
                snapshot_schema=document.snapshot["snapshotSchema"],
                template_version=document.snapshot["templateVersion"],
                issuance_context=document.snapshot["issuanceContext"],
                parcel_id=parcel_id,
                decision_id=source.registration_decision_id,
                application_id=source.registration_application_id,
                anchor_id=source.anchor_id,
                ownership_state_ref=document.snapshot["ownershipStateRef"],
                snapshot_canonical=document.canonical,
                snapshot_sha256=document.sha256,
                generated_at=generated_at,
                subject=principal.subject,
                key=key,
                request_sha256=fingerprint,
                correlation_id=correlation_id_var.get(),
                transfer_id=replacement.transfer_id if replacement else None,
                supersedes_id=replacement.supersedes_certificate_id if replacement else None,
            )
            if inserted is not None:
                break
            # Under the parcel lock only a number / public-id collision is possible.
            logger.warning("certificate_identifier_collision_retry")
        else:  # pragma: no cover - 2**-40 per attempt
            raise CertificateError(
                "certificate_number_unavailable", "Please retry.", http_status=503
            )
        row = await repo.get_certificate(session, certificate_id)
        assert row is not None
        await repo.add_history(
            session,
            row.id,
            "PREPARED",
            principal.subject,
            correlation_id_var.get(),
            {
                "certificateNumber": row.certificate_number,
                "snapshotSha256": row.snapshot_sha256,
                "templateVersion": row.template_version,
                "issuanceContext": row.issuance_context,
                **({"transferId": str(replacement.transfer_id)} if replacement is not None else {}),
            },
        )
        await audit.record(
            session,
            principal,
            "CERTIFICATE_PREPARED",
            "SUCCESS",
            "CERTIFICATE",
            row.id,
            row.registration_application_id,
            {
                "parcelId": str(parcel_id),
                "certificateNumber": row.certificate_number,
                "snapshotSha256": row.snapshot_sha256,
                "issuanceContext": row.issuance_context,
            },
        )
    return row, True


async def _store_artefact(
    session: AsyncSession,
    settings: Settings,
    storage: ObjectStorageService,
    principal: Principal,
    certificate: repo.CertificateRow,
) -> repo.CertificateRow:
    """Render, store, verify and record the PDF; create the ISSUE commitment."""
    try:
        pdf = await asyncio.to_thread(render_pdf, certificate.snapshot)
    except RenderError as exc:
        logger.error("certificate_render_failed", certificate_id=str(certificate.id))
        raise CertificateError(
            "certificate_render_failed",
            "The certificate PDF could not be generated.",
            http_status=500,
        ) from exc
    digest = bytes_sha256(pdf)
    key = build_object_key(StorageBucket.CERTIFICATES, extension="pdf")
    etag = await storage.put_object(
        StorageBucket.CERTIFICATES,
        key,
        pdf,
        content_type="application/pdf",
        metadata={"sha256": digest, "prototype": "true", "template": certificate.template_version},
    )
    head = await storage.head_object(StorageBucket.CERTIFICATES, key)
    if head.size_bytes != len(pdf) or head.user_metadata.get("sha256") != digest:
        await _delete_quietly(storage, key)
        raise CertificateError(
            "certificate_storage_unverified",
            "The stored certificate could not be verified.",
            http_status=503,
        )
    ledger_input = cc.issue_ledger_input(certificate.snapshot, certificate.snapshot_sha256, digest)
    ledger_json = canonical_json(ledger_input)
    async with session.begin():
        recorded = await repo.record_artefact(
            session, certificate.id, object_key=key, sha256=digest, size_bytes=len(pdf), etag=etag
        )
        if not recorded:
            # A concurrent replay recorded its own artefact first; ours is an orphan.
            current = await repo.get_certificate(session, certificate.id)
            assert current is not None
        else:
            await repo.insert_ledger_event(
                session,
                certificate_id=certificate.id,
                event_kind="ISSUE",
                ledger_key=cc.certificate_key_for(certificate.id),
                ledger_input=ledger_json,
                ledger_input_sha256=sha256_hex(ledger_json),
                channel_name=settings.fabric_channel,
                chaincode_name=settings.fabric_chaincode,
                chaincode_function="IssueCertificate",
                requested_by_subject=principal.subject,
                correlation_id=correlation_id_var.get(),
            )
            for event_type, details in (
                ("PDF_GENERATED", {"pdfSha256": digest, "sizeBytes": len(pdf)}),
                ("ANCHOR_REQUESTED", {"ledgerKey": cc.certificate_key_for(certificate.id)}),
            ):
                await repo.add_history(
                    session,
                    certificate.id,
                    event_type,
                    principal.subject,
                    correlation_id_var.get(),
                    details,
                )
            await audit.record(
                session,
                principal,
                "CERTIFICATE_PDF_GENERATED",
                "SUCCESS",
                "CERTIFICATE",
                certificate.id,
                certificate.registration_application_id,
                {
                    "pdfSha256": digest,
                    "sizeBytes": len(pdf),
                    "templateVersion": certificate.template_version,
                },
            )
            await audit.record(
                session,
                principal,
                "CERTIFICATE_ANCHOR_REQUESTED",
                "SUCCESS",
                "CERTIFICATE",
                certificate.id,
                certificate.registration_application_id,
                {"ledgerKey": cc.certificate_key_for(certificate.id)},
            )
            current = await repo.get_certificate(session, certificate.id)
            assert current is not None
    if not recorded:
        await _delete_quietly(storage, key)
    logger.info(
        "certificate_artefact_recorded", certificate_id=str(certificate.id), recorded=recorded
    )
    return current


async def _delete_quietly(storage: ObjectStorageService, key: str) -> None:
    try:
        await storage.delete_object(StorageBucket.CERTIFICATES, key)
    except Exception as exc:  # pragma: no cover - best effort orphan cleanup
        logger.warning("certificate_orphan_delete_failed", exception_type=type(exc).__name__)


async def issue_certificate(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    storage: ObjectStorageService,
    principal: Principal,
    parcel_id: UUID,
    *,
    key: str | None,
    process_now: bool,
) -> IssueResult:
    """Officer request. Idempotent per Idempotency-Key and per parcel."""
    clean_key = _require_key(key)
    fingerprint = _fingerprint(
        {"parcelId": str(parcel_id), "context": cc.ISSUANCE_INITIAL_REGISTRATION}
    )
    async with session.begin():
        existing = await repo.find_by_idempotency_key(session, parcel_id, clean_key)
        live = existing or await repo.find_live_certificate(session, parcel_id)
    if existing is not None and existing.request_sha256 != fingerprint:
        raise CertificateError(
            "idempotency_key_reused", "This Idempotency-Key was used for a different request."
        )
    created = False
    if live is None:
        eligibility = await check_eligibility(session, settings, gateway, principal, parcel_id)
        if not eligibility.eligible:
            raise CertificateError(
                "certificate_not_eligible",
                "The parcel does not meet the certificate issuance preconditions.",
                problems=list(eligibility.problems),
                registrationVerification=eligibility.registration_verification,
            )
        certificate, created = await _prepare(
            session, settings, principal, parcel_id, clean_key, fingerprint
        )
    else:
        certificate = live
    if not created:
        async with session.begin():
            await audit.record(
                session,
                principal,
                "CERTIFICATE_ISSUE_REQUESTED",
                "REPLAYED",
                "CERTIFICATE",
                certificate.id,
                certificate.registration_application_id,
                {"status": certificate.status},
            )
    if certificate.status == "PREPARING":
        certificate = await _store_artefact(session, settings, storage, principal, certificate)
    processed, detail = False, None
    if process_now and settings.fabric_enabled and certificate.status == "PENDING_ANCHOR":
        outcome = await process_now_for(
            session, settings, gateway, principal, certificate.id, "ISSUE"
        )
        if outcome is not None:
            processed, detail = True, outcome.detail
        else:
            detail = "Queued: the anchoring worker is processing it."
    async with session.begin():
        final = await repo.get_certificate(session, certificate.id)
    assert final is not None
    return IssueResult(final, created, not created, processed, detail)


# ---------------------------------------------------------------------------
# Ledger delivery (worker, or inline for an officer request)
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class ProcessOutcome:
    event_id: UUID
    status: str
    detail: str


def backoff_seconds(settings: Settings, attempt_no: int) -> float:
    return anchoring.backoff_seconds(settings, attempt_no)


def _ledger_record(found: LedgerCertificate | None, kind: str) -> LedgerCertificateRecord | None:
    if found is None:
        return None
    return found.issuance if kind == "ISSUE" else found.revocation


async def _finish_attempt(session: AsyncSession, attempt_id: UUID, **fields: Any) -> None:
    # The attempt log is the shared M7 table; finishing a row is the same SQL.
    await anchor_repo.finish_attempt(session, attempt_id, **fields)


async def _mark_delivered(
    session: AsyncSession,
    gateway: BlockchainGateway,
    event: repo.LedgerEventRow,
    worker_id: str,
    record: LedgerCertificateRecord,
    block_number: int | None,
    via: str,
) -> None:
    if block_number is None:
        try:
            block_number = (await gateway.lookup_transaction(record.tx_id)).block_number
        except GatewayError as exc:
            logger.warning("certificate_block_lookup_failed", classification=exc.classification)
    actor = _actor_for(worker_id)
    async with session.begin():
        if not await repo.update_ledger_event(
            session,
            event.id,
            worker_id,
            status="ANCHORED",
            fabric_tx_id=record.tx_id,
            block_number=block_number,
            ledger_tx_timestamp=record.tx_timestamp,
            confirmed_at=_now(),
            locked_until=None,
            locked_by=None,
            last_error_class=None,
            last_error_detail=None,
        ):
            logger.warning("certificate_lease_lost", event_id=str(event.id), worker_id=worker_id)
            return
        facts = {
            "fabricTxId": record.tx_id,
            "blockNumber": block_number,
            "via": via,
            "ledgerKey": event.ledger_key,
        }
        if event.event_kind == "ISSUE":
            await repo.mark_issued(session, event.certificate_id)
            await repo.add_history(
                session,
                event.certificate_id,
                "ISSUED",
                actor.subject,
                correlation_id_var.get(),
                facts,
            )
            await _link_replacement(session, actor, event.certificate_id)
            action = "CERTIFICATE_ISSUED"
        else:
            await repo.add_history(
                session,
                event.certificate_id,
                "REVOCATION_ANCHORED",
                actor.subject,
                correlation_id_var.get(),
                facts,
            )
            action = "CERTIFICATE_REVOCATION_ANCHORED"
        await audit.record(
            session,
            actor,
            action,
            "SUCCESS",
            "CERTIFICATE",
            event.certificate_id,
            event.registration_application_id,
            {**facts, "certificateNumber": event.certificate_number},
        )
    logger.info(
        "certificate_commitment_confirmed", event_id=str(event.id), kind=event.event_kind, via=via
    )


async def _link_replacement(session: AsyncSession, actor: Principal, certificate_id: UUID) -> None:
    """PR1-M9: an ISSUED replacement links the certificate it supersedes, in the same transaction."""
    certificate = await repo.get_certificate(session, certificate_id)
    if certificate is None or certificate.transfer_id is None:
        return
    if certificate.supersedes_certificate_id is not None and await repo.link_successor(
        session, certificate.supersedes_certificate_id, certificate.id
    ):
        await repo.add_history(
            session,
            certificate.supersedes_certificate_id,
            "SUCCESSOR_LINKED",
            actor.subject,
            correlation_id_var.get(),
            {
                "successorCertificateId": str(certificate.id),
                "successorCertificateNumber": certificate.certificate_number,
                "transferId": str(certificate.transfer_id),
            },
        )
    await transfer_repo.add_event(
        session,
        certificate.transfer_id,
        "REPLACEMENT_ISSUED",
        actor.subject,
        correlation_id_var.get(),
        {
            "certificateId": str(certificate.id),
            "certificateNumber": certificate.certificate_number,
            "supersedesCertificateId": (
                str(certificate.supersedes_certificate_id)
                if certificate.supersedes_certificate_id
                else None
            ),
        },
    )
    await audit.record(
        session,
        actor,
        "TRANSFER_REPLACEMENT_CERTIFICATE_ISSUED",
        "SUCCESS",
        "OWNERSHIP_TRANSFER",
        certificate.transfer_id,
        None,
        {"certificateId": str(certificate.id), "certificateNumber": certificate.certificate_number},
    )


async def _fail(
    session: AsyncSession,
    settings: Settings,
    event: repo.LedgerEventRow,
    worker_id: str,
    attempt_no: int,
    error: GatewayError,
) -> str:
    exhausted = attempt_no >= settings.anchor_max_attempts
    if not error.retryable or exhausted:
        new_status = "FAILED_PERMANENT"
        error_class = "RETRY_EXHAUSTED" if error.retryable and exhausted else error.classification
        next_at = _now()
    else:
        new_status = "FAILED_RETRYABLE"
        error_class = error.classification
        next_at = _now() + timedelta(seconds=backoff_seconds(settings, attempt_no))
    actor = _actor_for(worker_id)
    async with session.begin():
        if not await repo.update_ledger_event(
            session,
            event.id,
            worker_id,
            status=new_status,
            next_attempt_at=next_at,
            last_error_class=error_class,
            last_error_detail=error.detail or error.classification,
            last_error_at=_now(),
            locked_until=None,
            locked_by=None,
        ):
            logger.warning("certificate_lease_lost", event_id=str(event.id), worker_id=worker_id)
            return event.status
        if (
            event.event_kind == "ISSUE"
            and new_status == "FAILED_PERMANENT"
            and error_class in UNRECOVERABLE_ISSUE_CLASSES
            and await repo.mark_failed(session, event.certificate_id, error_class)
        ):
            await repo.add_history(
                session,
                event.certificate_id,
                "ISSUE_FAILED",
                actor.subject,
                correlation_id_var.get(),
                {"errorClass": error_class},
            )
        await audit.record(
            session,
            actor,
            "CERTIFICATE_ANCHOR_ATTEMPT_FAILED",
            "FAILED",
            "CERTIFICATE",
            event.certificate_id,
            event.registration_application_id,
            {
                "kind": event.event_kind,
                "attempt": attempt_no,
                "errorClass": error_class,
                "submitted": error.submitted,
                "toStatus": new_status,
            },
        )
    logger.warning(
        "certificate_attempt_failed",
        event_id=str(event.id),
        attempt=attempt_no,
        classification=error.classification,
        submitted=error.submitted,
        to_status=new_status,
    )
    return new_status


async def process_claimed_event(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    event: repo.LedgerEventRow,
    worker_id: str,
) -> ProcessOutcome:
    """One attempt for a leased commitment. Never holds a transaction across a ledger call."""
    attempt_no = event.attempt_count + 1
    correlation = correlation_id_var.get()
    expected = event.ledger_input_dict
    fields = FIELDS_BY_KIND[event.event_kind]
    function = FUNCTION_BY_KIND[event.event_kind]

    # The stored commitment is canonical JSON (sorted keys): compare field SETS.
    if sha256_hex(event.ledger_input) != event.ledger_input_sha256 or set(expected) != set(fields):
        error = GatewayError(
            "SNAPSHOT_INVALID", retryable=False, submitted="NO", detail="commitment hash mismatch"
        )
        return ProcessOutcome(
            event.id,
            await _fail(session, settings, event, worker_id, attempt_no, error),
            "commitment invalid",
        )

    async with session.begin():
        await repo.abandon_open_attempts(session, event.id)
        await repo.update_ledger_event(session, event.id, worker_id, attempt_count=attempt_no)
        reconcile_id = await repo.insert_attempt(
            session,
            event=event,
            attempt_no=attempt_no,
            operation="RECONCILE",
            function=FUNCTION_RECONCILE,
            worker_id=worker_id,
            correlation_id=correlation,
        )

    # 1. Reconcile: the ledger is asked first, every time.
    try:
        found = _ledger_record(await gateway.get_certificate(event.ledger_key), event.event_kind)
    except GatewayError as exc:
        async with session.begin():
            await _finish_attempt(
                session,
                reconcile_id,
                outcome="FAILED",
                error_class=exc.classification,
                error_submitted=exc.submitted,
                error_detail=exc.detail,
            )
        return ProcessOutcome(
            event.id,
            await _fail(session, settings, event, worker_id, attempt_no, exc),
            f"reconcile failed: {exc.classification}",
        )
    if found is not None:
        if found.input_fields(fields) == expected:
            async with session.begin():
                await _finish_attempt(
                    session, reconcile_id, outcome="FOUND_ON_LEDGER", fabric_tx_id=found.tx_id
                )
            await _mark_delivered(session, gateway, event, worker_id, found, None, "reconcile")
            return ProcessOutcome(event.id, "ANCHORED", "found on ledger")
        conflict = GatewayError(
            "ANCHOR_CONFLICT",
            retryable=False,
            submitted="NO",
            detail="the ledger holds different content under this certificate key",
        )
        async with session.begin():
            await _finish_attempt(
                session,
                reconcile_id,
                outcome="CONFLICT",
                fabric_tx_id=found.tx_id,
                error_class="ANCHOR_CONFLICT",
                error_submitted="NO",
                error_detail=conflict.detail,
            )
        return ProcessOutcome(
            event.id,
            await _fail(session, settings, event, worker_id, attempt_no, conflict),
            "ledger conflict",
        )

    # 2. Not on the ledger: record the intent durably, then submit.
    async with session.begin():
        await _finish_attempt(session, reconcile_id, outcome="NOT_ON_LEDGER")
        if not await repo.update_ledger_event(
            session,
            event.id,
            worker_id,
            status="SUBMITTED",
            submitted_at=_now(),
            locked_until=_now() + timedelta(seconds=settings.anchor_lease_seconds),
        ):
            return ProcessOutcome(event.id, event.status, "lease lost before submit")
        submit_id = await repo.insert_attempt(
            session,
            event=event,
            attempt_no=attempt_no,
            operation="SUBMIT",
            function=function,
            worker_id=worker_id,
            correlation_id=correlation,
        )
    try:
        result = await gateway.submit_certificate(function, canonical_json(expected))
    except GatewayError as exc:
        async with session.begin():
            await _finish_attempt(
                session,
                submit_id,
                outcome="FAILED",
                fabric_tx_id=exc.transaction_id,
                error_class=exc.classification,
                error_submitted=exc.submitted,
                error_detail=exc.detail,
            )
        return ProcessOutcome(
            event.id,
            await _fail(session, settings, event, worker_id, attempt_no, exc),
            f"submit failed: {exc.classification}",
        )
    if result.record.input_fields(fields) != expected:  # pragma: no cover - chaincode refuses this
        conflict = GatewayError(
            "ANCHOR_CONFLICT",
            retryable=False,
            submitted="YES",
            detail="ledger returned other content",
        )
        async with session.begin():
            await _finish_attempt(
                session,
                submit_id,
                outcome="CONFLICT",
                fabric_tx_id=result.transaction_id,
                error_class="ANCHOR_CONFLICT",
                error_submitted="YES",
                error_detail=conflict.detail,
            )
        return ProcessOutcome(
            event.id,
            await _fail(session, settings, event, worker_id, attempt_no, conflict),
            "ledger conflict",
        )
    replay = result.outcome.startswith("ALREADY_")
    async with session.begin():
        await _finish_attempt(
            session,
            submit_id,
            outcome="ALREADY_ANCHORED" if replay else "COMMITTED",
            fabric_tx_id=result.transaction_id,
            block_number=result.block_number,
            validation_code=result.validation_code,
        )
    block = result.block_number if result.record.tx_id == result.transaction_id else None
    await _mark_delivered(session, gateway, event, worker_id, result.record, block, "submit")
    return ProcessOutcome(event.id, "ANCHORED", result.outcome)


async def process_now_for(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    principal: Principal,
    certificate_id: UUID,
    kind: str,
) -> ProcessOutcome | None:
    """Attempt delivery inline for an officer request, if no worker holds it."""
    async with session.begin():
        event = await repo.find_ledger_event(session, certificate_id, kind)
        if event is None or event.status == "ANCHORED":
            return None
        claimed = await repo.claim_ledger_event(
            session,
            worker_id=f"user:{principal.subject}",
            lease_seconds=settings.anchor_lease_seconds,
            event_id=event.id,
        )
    if claimed is None:
        return None
    return await process_claimed_event(
        session, settings, gateway, claimed, f"user:{principal.subject}"
    )


async def retry_commitment(
    session: AsyncSession, principal: Principal, certificate_id: UUID, kind: str
) -> repo.LedgerEventRow:
    """Re-queue a FAILED_* commitment (explicit officer/admin action)."""
    async with session.begin():
        event = await repo.find_ledger_event(session, certificate_id, kind, for_update=True)
        if event is None:
            raise CertificateError(
                "commitment_not_found", "No such ledger commitment.", http_status=404
            )
        certificate = await repo.get_certificate(session, certificate_id)
        assert certificate is not None
        if (
            event.status not in ("FAILED_RETRYABLE", "FAILED_PERMANENT")
            or certificate.status == "FAILED"
        ):
            raise CertificateError(
                "commitment_not_retryable",
                "This ledger commitment is not retryable.",
                currentStatus=event.status,
            )
        await repo.update_ledger_event(
            session,
            event.id,
            None,
            status="PENDING",
            next_attempt_at=_now(),
            locked_until=None,
            locked_by=None,
        )
        await repo.add_history(
            session,
            certificate_id,
            "ANCHOR_RETRY_REQUESTED",
            principal.subject,
            correlation_id_var.get(),
            {"kind": kind, "fromStatus": event.status, "lastErrorClass": event.last_error_class},
        )
        await audit.record(
            session,
            principal,
            "CERTIFICATE_ANCHOR_RETRY_REQUESTED",
            "SUCCESS",
            "CERTIFICATE",
            certificate_id,
            certificate.registration_application_id,
            {"kind": kind, "fromStatus": event.status},
        )
        refreshed = await repo.find_ledger_event(session, certificate_id, kind)
    assert refreshed is not None
    return refreshed


# ---------------------------------------------------------------------------
# Revocation
# ---------------------------------------------------------------------------
async def revoke_certificate(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    principal: Principal,
    certificate_id: UUID,
    *,
    reason_code: str,
    reason: str | None,
    key: str | None,
    process_now: bool,
) -> tuple[repo.CertificateRow, bool, str | None]:
    """Revoke an ISSUED certificate: off-chain at once, then append a ledger event.

    The PDF, the snapshot and the ledger issuance record are never modified or
    deleted. Public verification returns REVOKED from the moment of revocation.
    Returns (certificate, replayed, process_detail).
    """
    _require_key(key)
    clean = (reason or "").strip()
    if not clean:
        raise CertificateError(
            "reason_required", "A revocation reason is required.", http_status=422
        )
    if len(clean) > MAX_REASON:
        raise CertificateError(
            "text_too_long", f"The reason is limited to {MAX_REASON} characters.", http_status=422
        )
    if reason_code not in cc.REVOCATION_REASON_CODES:
        raise CertificateError(
            "reason_code_invalid", "Unsupported revocation reason code.", http_status=422
        )
    replayed = False
    async with session.begin():
        certificate = await repo.get_certificate(session, certificate_id, for_update=True)
        if certificate is None:
            raise CertificateError("certificate_not_found", "No such certificate.", http_status=404)
        if certificate.status == "REVOKED":
            if (
                certificate.revocation_reason_code != reason_code
                or certificate.revocation_reason != clean
            ):
                raise CertificateError(
                    "certificate_already_revoked", "This certificate is already revoked."
                )
            replayed = True
            await audit.record(
                session,
                principal,
                "CERTIFICATE_REVOKED",
                "REPLAYED",
                "CERTIFICATE",
                certificate.id,
                certificate.registration_application_id,
                {},
            )
        elif certificate.status != "ISSUED":
            raise CertificateError(
                "certificate_not_revocable",
                f"A {certificate.status} certificate cannot be revoked.",
                currentStatus=certificate.status,
            )
        else:
            revoked_at = _now()
            await repo.mark_revoked(
                session,
                certificate.id,
                revoked_at=revoked_at,
                subject=principal.subject,
                reason_code=reason_code,
                reason=clean,
            )
            ledger_input = cc.revoke_ledger_input(
                certificate_id=certificate.id,
                revocation_ref=uuid.uuid4(),
                reason_code=reason_code,
                reason=clean,
                revoked_at=revoked_at,
            )
            ledger_json = canonical_json(ledger_input)
            await repo.insert_ledger_event(
                session,
                certificate_id=certificate.id,
                event_kind="REVOKE",
                ledger_key=cc.certificate_key_for(certificate.id),
                ledger_input=ledger_json,
                ledger_input_sha256=sha256_hex(ledger_json),
                channel_name=settings.fabric_channel,
                chaincode_name=settings.fabric_chaincode,
                chaincode_function="RevokeCertificate",
                requested_by_subject=principal.subject,
                correlation_id=correlation_id_var.get(),
            )
            await repo.add_history(
                session,
                certificate.id,
                "REVOKED",
                principal.subject,
                correlation_id_var.get(),
                {"reasonCode": reason_code, "reasonSha256": ledger_input["reasonSha256"]},
            )
            await audit.record(
                session,
                principal,
                "CERTIFICATE_REVOKED",
                "SUCCESS",
                "CERTIFICATE",
                certificate.id,
                certificate.registration_application_id,
                {"reasonCode": reason_code, "certificateNumber": certificate.certificate_number},
            )
    detail: str | None = None
    if process_now and settings.fabric_enabled:
        outcome = await process_now_for(
            session, settings, gateway, principal, certificate_id, "REVOKE"
        )
        detail = (
            outcome.detail
            if outcome is not None
            else "Queued: the anchoring worker is processing it."
        )
    async with session.begin():
        final = await repo.get_certificate(session, certificate_id)
    assert final is not None
    return final, replayed, detail


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class CertificateVerification:
    result: InternalResult
    public_status: PublicStatus
    certificate: repo.CertificateRow
    checks: dict[str, bool | None]
    registration_result: str | None
    ledger_pdf_sha256: str | None
    issue_tx_id: str | None
    detail: str
    verified_at: datetime


def public_status_for(result: InternalResult) -> PublicStatus:
    """Map the internal result to the deliberately small public vocabulary."""
    return {
        "MATCH": "VALID",
        "REVOKED": "REVOKED",
        "SUPERSEDED": "SUPERSEDED",
        "LEDGER_UNAVAILABLE": "UNAVAILABLE",
        "ARTEFACT_UNAVAILABLE": "UNAVAILABLE",
    }.get(result, "INVALID")  # type: ignore[return-value]


async def load_artefact(
    storage: ObjectStorageService, certificate: repo.CertificateRow
) -> bytes | None:
    """The stored PDF bytes, or None when absent."""
    if certificate.pdf_object_key is None:
        return None
    try:
        return await storage.get_object(StorageBucket.CERTIFICATES, certificate.pdf_object_key)
    except ObjectNotFoundError:
        return None


async def verify_certificate(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    storage: ObjectStorageService,
    certificate: repo.CertificateRow,
    *,
    principal: Principal | None,
    record_audit: bool,
) -> CertificateVerification:
    """Compare snapshot, stored PDF bytes, ledger commitment and the registration anchor.

    Read-only towards every store. A mismatch is reported (and recorded in the
    certificate history), never repaired.
    """
    checks: dict[str, bool | None] = {
        "snapshotSelfConsistent": sha256_hex(certificate.snapshot_canonical)
        == certificate.snapshot_sha256,
        "storedPdfMatches": None,
        "ledgerIssueMatches": None,
        "ledgerRevocationConsistent": None,
        "registrationVerified": None,
    }
    async with session.begin():
        issue = await repo.find_ledger_event(session, certificate.id, "ISSUE")
        revoke = await repo.find_ledger_event(session, certificate.id, "REVOKE")
    registration_result: str | None = None
    ledger_pdf: str | None = None
    result: InternalResult
    detail: str

    if (
        certificate.status in ("PREPARING", "PENDING_ANCHOR", "FAILED")
        or issue is None
        or issue.status != "ANCHORED"
    ):
        result, detail = "NOT_ANCHORED", "The certificate has no confirmed ledger commitment."
    else:
        try:
            ledger = await gateway.get_certificate(issue.ledger_key)
        except GatewayError as exc:
            ledger, ledger_error = None, exc.classification
        else:
            ledger_error = None
        stored = await load_artefact(storage, certificate)
        checks["storedPdfMatches"] = (
            None
            if stored is None
            else bytes_sha256(stored) == certificate.pdf_sha256
            and len(stored) == certificate.pdf_size_bytes
        )
        if ledger is not None:
            ledger_pdf = str(ledger.issuance.raw.get("pdfSha256"))
            checks["ledgerIssueMatches"] = (
                ledger.issuance.input_fields(cc.ISSUE_INPUT_FIELDS) == issue.ledger_input_dict
                and ledger.issuance.tx_id == issue.fabric_tx_id
                and ledger_pdf == certificate.pdf_sha256
            )
            if certificate.status == "REVOKED":
                checks["ledgerRevocationConsistent"] = ledger.revocation is not None or (
                    revoke is not None and revoke.status != "ANCHORED"
                )
            else:
                checks["ledgerRevocationConsistent"] = ledger.revocation is None
        if certificate.status in ("ISSUED",):
            report = await anchoring.verify_parcel(
                session,
                settings,
                gateway,
                principal or anchoring.SYSTEM_WORKER,
                certificate.parcel_id,
                record_audit=False,
            )
            registration_result = report.result
            checks["registrationVerified"] = report.result == "MATCH"
            if certificate.transfer_id is not None:
                # PR1-M9: a replacement certificate is only as good as the transfer it follows.
                # Imported here: transfers builds on this module (no import cycle at load).
                from app.services import transfers as transfer_service

                transfer_report = await transfer_service.verify_transfer(
                    session,
                    settings,
                    gateway,
                    principal or anchoring.SYSTEM_WORKER,
                    certificate.transfer_id,
                    record_audit=False,
                )
                checks["transferVerified"] = transfer_report.result == "MATCH"
                if transfer_report.result == "LEDGER_UNAVAILABLE":
                    registration_result = registration_result or "LEDGER_UNAVAILABLE"
                    ledger_error = ledger_error or "LEDGER_UNAVAILABLE"
        if certificate.status == "REVOKED":
            result, detail = "REVOKED", "The certificate was revoked."
        elif certificate.status == "SUPERSEDED":
            result, detail = "SUPERSEDED", "The certificate was superseded by a newer certificate."
        elif ledger_error is not None or registration_result == "LEDGER_UNAVAILABLE":
            result, detail = (
                "LEDGER_UNAVAILABLE",
                "The ledger could not be read. Nothing was changed.",
            )
        elif ledger is None:
            result, detail = "ANCHOR_NOT_FOUND", "The ledger has no record of this certificate."
        elif stored is None:
            result, detail = (
                "ARTEFACT_UNAVAILABLE",
                "The stored certificate file could not be read.",
            )
        elif all(v is True for v in checks.values()):
            result, detail = (
                "MATCH",
                "Snapshot, stored PDF, ledger commitment and registration agree.",
            )
        else:
            result = "MISMATCH"
            detail = "Integrity check failed: " + ", ".join(
                sorted(k for k, v in checks.items() if v is not True)
            )

    verified_at = _now()
    if result == "MISMATCH" or record_audit:
        async with session.begin():
            if result == "MISMATCH":
                await repo.add_history(
                    session,
                    certificate.id,
                    "VERIFICATION_MISMATCH",
                    principal.subject if principal else "public:verification",
                    correlation_id_var.get(),
                    {"failedChecks": sorted(k for k, v in checks.items() if v is False)},
                )
                logger.warning(
                    "certificate_verification_mismatch", certificate_id=str(certificate.id)
                )
            if record_audit and principal is not None:
                await audit.record(
                    session,
                    principal,
                    "CERTIFICATE_VERIFICATION_PERFORMED",
                    "SUCCESS"
                    if result in ("MATCH", "REVOKED", "SUPERSEDED", "NOT_ANCHORED")
                    else "FAILED",
                    "CERTIFICATE",
                    certificate.id,
                    certificate.registration_application_id,
                    {
                        "result": result,
                        "failedChecks": sorted(k for k, v in checks.items() if v is False),
                    },
                )
    return CertificateVerification(
        result=result,
        public_status=public_status_for(result),
        certificate=certificate,
        checks=checks,
        registration_result=registration_result,
        ledger_pdf_sha256=ledger_pdf,
        issue_tx_id=issue.fabric_tx_id if issue else None,
        detail=detail,
        verified_at=verified_at,
    )


async def read_verified_pdf(
    session: AsyncSession,
    storage: ObjectStorageService,
    principal: Principal,
    certificate: repo.CertificateRow,
) -> bytes:
    """The stored PDF, served only if its bytes still match the recorded SHA-256."""
    if certificate.status in ("PREPARING", "FAILED") or certificate.pdf_sha256 is None:
        raise CertificateError("certificate_not_available", "No certificate file exists yet.")
    data = await load_artefact(storage, certificate)
    if data is None:
        raise CertificateError(
            "certificate_file_unavailable",
            "The certificate file could not be read.",
            http_status=503,
        )
    if bytes_sha256(data) != certificate.pdf_sha256 or len(data) != certificate.pdf_size_bytes:
        async with session.begin():
            await repo.add_history(
                session,
                certificate.id,
                "VERIFICATION_MISMATCH",
                principal.subject,
                correlation_id_var.get(),
                {"failedChecks": ["storedPdfMatches"]},
            )
        logger.error("certificate_artefact_mismatch", certificate_id=str(certificate.id))
        raise CertificateError(
            "certificate_artefact_mismatch",
            "The stored certificate file failed its integrity check.",
        )
    return data


# ---------------------------------------------------------------------------
# Short-lived download links (citizen mobile app; no bearer header possible)
# ---------------------------------------------------------------------------
_DOWNLOAD_KEY = secrets.token_bytes(32)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def issue_download_token(
    certificate_id: UUID, subject: str, *, ttl: int = DOWNLOAD_TOKEN_TTL_SECONDS
) -> tuple[str, int]:
    """An HMAC-signed, 2-minute, single-certificate download token.

    The key is random per API process and never stored, so a restart revokes
    every outstanding link. The token carries no personal data (the subject is
    hashed) and cannot be widened to another certificate.
    """
    expires = int(time.time()) + ttl
    body = _b64(
        json.dumps(
            {
                "c": str(certificate_id),
                "e": expires,
                "s": hashlib.sha256(subject.encode()).hexdigest()[:16],
            },
            separators=(",", ":"),
        ).encode()
    )
    signature = _b64(hmac.new(_DOWNLOAD_KEY, body.encode(), hashlib.sha256).digest())
    return f"{body}.{signature}", ttl


def redeem_download_token(token: str) -> UUID:
    try:
        body, signature = token.split(".", 1)
        expected = _b64(hmac.new(_DOWNLOAD_KEY, body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("bad signature")
        claims = json.loads(_unb64(body))
        if int(claims["e"]) < int(time.time()):
            raise ValueError("expired")
        return UUID(str(claims["c"]))
    except (ValueError, KeyError, TypeError) as exc:
        raise CertificateError(
            "download_link_invalid",
            "This download link is invalid or has expired.",
            http_status=404,
        ) from exc
