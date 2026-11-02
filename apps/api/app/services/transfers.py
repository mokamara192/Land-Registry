"""PR1-M9 ownership transfer: request, review, atomic approval, ledger anchoring,
verification and the replacement certificate.

PROTOTYPE: a transfer here is a prototype workflow record on synthetic data. It
is NOT a legally binding Sierra Leone conveyance. The formalities a real
transfer needs (instruments, signatures, consents, taxes, stamp duty,
government approvals) are not modelled: LEGAL VALIDATION REQUIRED.

Authoritative-system rule (ADR-0003, ADR-0017 proposed): PostgreSQL/PostGIS is
the system of record. Fabric is integrity evidence only.

    current owner --request--> SUBMITTED --officer--> UNDER_REVIEW
        --approve (ONE database transaction)--> APPROVED
            previous interest closed (never edited or deleted)
            new interest opened for the transferee (new identity)
            previous ISSUED certificate -> SUPERSEDED
            transfer anchor snapshot (PENDING)
        --worker / inline, no transaction held open--> transfer anchor ANCHORED
        --verify MATCH--> replacement certificate via the M8 pipeline -> ISSUED
    reject (SUBMITTED | UNDER_REVIEW) -> REJECTED, ownership untouched
    cancel (owner, SUBMITTED only)     -> CANCELLED, ownership untouched

If Fabric is unavailable after approval nothing is rolled back: the transferee
stays the current owner, the previous certificate stays SUPERSEDED, the anchor
is retried and reconciled, and no replacement certificate is issued until the
transfer anchor verifies MATCH. Nothing here fabricates a ledger result.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from fastapi import status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.blockchain import transfer_canonical as tc
from app.blockchain.canonical import CanonicalizationError, canonical_json, sha256_hex
from app.blockchain.gateway import (
    BlockchainGateway,
    GatewayError,
    LedgerTransfer,
)
from app.core.config import Settings
from app.core.errors import DomainError
from app.core.logging import correlation_id_var, get_logger
from app.core.security import Principal
from app.repositories import anchoring as anchor_repo
from app.repositories import applications as app_repo
from app.repositories import certificates as cert_repo
from app.repositories import transfers as repo
from app.services import anchoring, audit
from app.services import certificates as cert_service
from app.services.name_masking import mask_name
from app.services.public_verification import SlidingWindowLimiter
from app.services.storage import ObjectStorageService
from app.workflow.transfers import OWNERSHIP_TRANSFER as TRANSFER_WORKFLOW

logger = get_logger(__name__)

MAX_IDEMPOTENCY_KEY_LENGTH = 200
MAX_NOTES = 1000
MAX_TEXT = 2000
#: PR1 narrow model (LEGAL VALIDATION REQUIRED for anything wider).
TRANSFERABLE_INTEREST_TYPES = ("FREEHOLD_SOLE",)
RECIPIENT_CODE_PATTERN = re.compile(
    r"^RCP-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$"
)
STATE_REF_PATTERN = re.compile(
    r"^osr:v1:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
#: Recipient-code lookups per citizen per minute (anti-enumeration; in-process).
RECIPIENT_LOOKUPS_PER_MINUTE = 10
#: A ledger refusal of these classes needs investigation, never an automatic retry.
UNRECOVERABLE_CLASSES = frozenset({"ANCHOR_CONFLICT", "SNAPSHOT_INVALID", "CHAINCODE_VALIDATION"})
#: Integrity results that block an approval. LEDGER_UNAVAILABLE does not: it is
#: not a known mismatch, and the ledger is not the ownership authority.
BLOCKING_RESULTS = frozenset({"MISMATCH", "ANCHOR_NOT_FOUND", "NOT_ANCHORED"})

TransferVerificationResult = Literal[
    "MATCH", "MISMATCH", "NOT_ANCHORED", "ANCHOR_NOT_FOUND", "LEDGER_UNAVAILABLE"
]

recipient_limiter = SlidingWindowLimiter()


class TransferError(DomainError):
    code = "transfer_error"
    http_status = status.HTTP_409_CONFLICT

    def __init__(self, code: str, message: str, *, http_status: int = 409, **details: Any) -> None:
        self.code = code
        self.http_status = http_status
        super().__init__(message, details=details or None)


def _now() -> datetime:
    return datetime.now(UTC)


def _require_key(key: str | None) -> str:
    if key is None or not key.strip() or len(key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise TransferError(
            "idempotency_key_required", "A valid Idempotency-Key is required.", http_status=422
        )
    return key.strip()


def _clean(value: str | None, limit: int = MAX_TEXT) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > limit:
        raise TransferError(
            "text_too_long", f"Text fields are limited to {limit} characters.", http_status=422
        )
    return cleaned


def _fingerprint(value: dict[str, Any]) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()


def _actor_for(worker_id: str) -> Principal:
    if worker_id.startswith("worker:"):
        return anchoring.SYSTEM_WORKER
    subject = worker_id.removeprefix("user:")
    return Principal(
        subject=subject, username=subject, email=None, roles=frozenset(), client_id="sl-dlrbvp-api"
    )


async def _audited[T](
    session: AsyncSession,
    principal: Principal,
    action: str,
    resource_id: UUID | None,
    operation: Callable[[], Awaitable[T]],
) -> T:
    """Run an operation; record any refusal in its own transaction, then re-raise."""
    try:
        return await operation()
    except DomainError as exc:
        await audit.record_outside(
            session,
            principal,
            action,
            audit.outcome_for(exc),
            "OWNERSHIP_TRANSFER",
            resource_id,
            None,
            {"code": exc.code},
        )
        raise


def _not_found() -> TransferError:
    return TransferError("transfer_not_found", "No such transfer.", http_status=404)


# ---------------------------------------------------------------------------
# Eligibility (server-side only; the client never decides)
# ---------------------------------------------------------------------------
def ownership_problems(ownership: repo.ParcelOwnership, person_id: UUID | None) -> list[str]:
    """Is `person_id` the sole current owner of a whole, transferable interest?"""
    problems: list[str] = []
    if ownership.parcel_status != "REGISTERED" or ownership.registered_at is None:
        problems.append("parcel_not_registered")
    if len(ownership.current) != 1:
        problems.append("ownership_not_single_current_interest")
        return problems
    interest = ownership.current[0]
    if person_id is None or interest.person_id != person_id:
        problems.append("not_current_owner")
    if interest.interest_type not in TRANSFERABLE_INTEREST_TYPES:
        problems.append("interest_type_not_transferable")
    if interest.share_numerator != interest.share_denominator:
        problems.append("ownership_share_not_whole")
    if ownership.current_state_ref is None:
        problems.append("ownership_state_unknown")
    return problems


async def integrity_problems(session: AsyncSession, ownership: repo.ParcelOwnership) -> list[str]:
    """Known integrity problems of the registration/ownership chain (no ledger call).

    A known MISMATCH blocks a transfer pending investigation. The live
    recomputation of the registration snapshot and of the previous transfer's
    snapshot catches a tampered database without needing Fabric.
    """
    problems: list[str] = []
    if ownership.registration_anchor_status != "ANCHORED" or ownership.ledger_status != "ANCHORED":
        problems.append("registration_not_anchored")
    else:
        try:
            live = await anchoring.build_documents(session, ownership.parcel_id)
        except CanonicalizationError:
            live = None
        if live is None or live.payload_sha256 != ownership.registration_payload_sha256:
            problems.append("registration_integrity_mismatch")
    if len(ownership.current) == 1 and ownership.current[0].transfer_id is not None:
        previous_id = ownership.current[0].transfer_id
        anchor = await repo.find_anchor(session, previous_id)
        if anchor is None or anchor.status != "ANCHORED":
            problems.append("previous_transfer_not_anchored")
        else:
            previous = await repo.get_transfer(session, previous_id)
            live_docs = await live_documents(session, previous) if previous else None
            if live_docs is None or not _snapshot_consistent(anchor, live_docs):
                problems.append("previous_transfer_integrity_mismatch")
    return problems


async def certificate_problems(session: AsyncSession, parcel_id: UUID) -> list[str]:
    live = await cert_repo.find_live_certificate(session, parcel_id)
    if live is not None and live.status in ("PREPARING", "PENDING_ANCHOR"):
        return ["certificate_issuance_in_progress"]
    return []


# ---------------------------------------------------------------------------
# Recipient code (opaque; no people search)
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class RecipientPreview:
    recipient_code: str
    masked_name: str | None


def normalise_code(code: str) -> str:
    return code.strip().upper()


async def my_recipient_code(session: AsyncSession, principal: Principal) -> str:
    """The caller's own recipient code (creating their synthetic profile once if needed)."""
    async with session.begin():
        await app_repo.ensure_citizen_profile(
            session, principal.subject, principal.full_name or principal.username
        )
        profile = await repo.profile_by_subject(session, principal.subject)
    assert profile is not None
    return profile.recipient_ref


def _rate_limit_lookup(principal: Principal) -> None:
    if not recipient_limiter.allow(f"rcp:{principal.subject}", RECIPIENT_LOOKUPS_PER_MINUTE):
        raise TransferError(
            "rate_limited",
            "Too many recipient code lookups. Please wait a minute and try again.",
            http_status=429,
        )


async def resolve_recipient(
    session: AsyncSession, principal: Principal, code: str
) -> RecipientPreview:
    """Confirm a recipient code before submitting: a masked name only, never contact data."""

    async def operation() -> RecipientPreview:
        _rate_limit_lookup(principal)
        clean = normalise_code(code)
        if not RECIPIENT_CODE_PATTERN.fullmatch(clean):
            raise TransferError(
                "recipient_not_found", "No citizen matches this recipient code.", http_status=404
            )
        async with session.begin():
            recipient = await repo.profile_by_recipient_ref(session, clean)
        if recipient is None:
            raise TransferError(
                "recipient_not_found", "No citizen matches this recipient code.", http_status=404
            )
        if recipient.keycloak_subject == principal.subject:
            raise TransferError(
                "recipient_is_self", "You cannot transfer a parcel to yourself.", http_status=422
            )
        return RecipientPreview(clean, mask_name(recipient.display_name))

    return await _audited(session, principal, "TRANSFER_RECIPIENT_RESOLVED", None, operation)


# ---------------------------------------------------------------------------
# Request and cancellation (current owner)
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class RequestResult:
    transfer: repo.TransferRow
    created: bool
    replayed: bool


async def request_transfer(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    *,
    parcel_id: UUID,
    recipient_code: str,
    expected_ownership_state_ref: str,
    notes: str | None,
    key: str | None,
) -> RequestResult:
    """Create a SUBMITTED transfer. Changes no ownership, certificate or ledger state."""

    async def operation() -> RequestResult:
        clean_key = _require_key(key)
        clean_notes = _clean(notes, MAX_NOTES)
        code = normalise_code(recipient_code)
        fingerprint = _fingerprint(
            {
                "parcelId": str(parcel_id),
                "recipientCode": code,
                "expectedOwnershipStateRef": expected_ownership_state_ref,
                "notes": clean_notes,
            }
        )
        async with session.begin():
            existing = await repo.find_by_requester_key(session, principal.subject, clean_key)
        if existing is not None:
            if existing.request_fingerprint != fingerprint:
                raise TransferError(
                    "idempotency_key_reused",
                    "This Idempotency-Key was used for a different transfer request.",
                )
            async with session.begin():
                await audit.record(
                    session,
                    principal,
                    "TRANSFER_REQUESTED",
                    "REPLAYED",
                    "OWNERSHIP_TRANSFER",
                    existing.id,
                    None,
                    {"status": existing.status},
                )
            return RequestResult(existing, created=False, replayed=True)
        if not STATE_REF_PATTERN.fullmatch(expected_ownership_state_ref):
            raise TransferError(
                "expected_ownership_state_invalid",
                "The expected ownership state reference is malformed.",
                http_status=422,
            )
        _rate_limit_lookup(principal)
        if not RECIPIENT_CODE_PATTERN.fullmatch(code):
            raise TransferError(
                "recipient_not_found", "No citizen matches this recipient code.", http_status=422
            )
        async with session.begin():
            owner = await repo.profile_by_subject(session, principal.subject)
            if not await repo.lock_parcel(session, parcel_id):
                raise TransferError("parcel_not_found", "No such parcel.", http_status=404)
            ownership = await repo.parcel_ownership(session, parcel_id)
            assert ownership is not None
            problems = ownership_problems(ownership, owner.person_id if owner else None)
            if "not_current_owner" in problems or owner is None:
                raise TransferError(
                    "transfer_not_current_owner",
                    "Only the current owner of record can request a transfer of this parcel.",
                    http_status=403,
                )
            if problems:
                raise TransferError(
                    "transfer_not_eligible",
                    "This parcel cannot be transferred in the prototype.",
                    problems=problems,
                )
            if ownership.current_state_ref != expected_ownership_state_ref:
                raise TransferError(
                    "transfer_stale",
                    "The ownership of this parcel changed since it was loaded. Reload it.",
                    currentOwnershipStateRef=ownership.current_state_ref,
                )
            active = await repo.find_active_for_parcel(session, parcel_id)
            if active is not None:
                raise TransferError(
                    "transfer_already_pending",
                    "A transfer of this parcel is already pending.",
                )
            recipient = await repo.profile_by_recipient_ref(session, code)
            if recipient is None:
                raise TransferError(
                    "recipient_not_found",
                    "No citizen matches this recipient code.",
                    http_status=422,
                )
            if recipient.person_id == owner.person_id:
                raise TransferError(
                    "recipient_is_owner",
                    "The recipient is already the owner of this parcel.",
                    http_status=422,
                )
            blocking = await integrity_problems(session, ownership) + await certificate_problems(
                session, parcel_id
            )
            if blocking:
                raise TransferError(
                    "transfer_not_eligible",
                    "This parcel cannot be transferred until its records are consistent.",
                    problems=blocking,
                )
            interest = ownership.current[0]
            transfer_id = uuid.uuid4()
            requested_at = _now()
            inserted = None
            for _ in range(5):
                transfer_ref = tc.new_transfer_ref(requested_at.year)
                request_canonical, request_sha = tc.build_request(
                    tc.RequestFacts(
                        transfer_id=transfer_id,
                        transfer_ref=transfer_ref,
                        parcel_id=parcel_id,
                        parcel_ref=ownership.parcel_ref,
                        from_interest_id=interest.id,
                        from_party_id=owner.person_id,
                        expected_ownership_state_ref=expected_ownership_state_ref,
                        to_party_id=recipient.person_id,
                        to_recipient_ref=recipient.recipient_ref,
                        interest_type=interest.interest_type,
                        share_numerator=interest.share_numerator,
                        share_denominator=interest.share_denominator,
                        notes=clean_notes,
                        requested_at=requested_at,
                    )
                )
                inserted = await repo.insert_transfer(
                    session,
                    id=transfer_id,
                    transfer_ref=transfer_ref,
                    parcel_id=parcel_id,
                    from_interest_id=interest.id,
                    from_person_id=owner.person_id,
                    expected_ref=expected_ownership_state_ref,
                    to_person_id=recipient.person_id,
                    to_recipient_ref=recipient.recipient_ref,
                    to_ref=tc.ownership_state_ref_for_transfer(transfer_id),
                    interest_type=interest.interest_type,
                    num=interest.share_numerator,
                    den=interest.share_denominator,
                    notes=clean_notes,
                    request_canonical=request_canonical,
                    request_sha256=request_sha,
                    subject=principal.subject,
                    requested_at=requested_at,
                    key=clean_key,
                    fingerprint=fingerprint,
                    correlation_id=correlation_id_var.get(),
                )
                if inserted is not None:
                    break
                if await repo.find_by_requester_key(session, principal.subject, clean_key):
                    raise TransferError(
                        "transfer_request_in_progress", "This request is already being processed."
                    )
                if await repo.find_active_for_parcel(session, parcel_id):
                    raise TransferError(
                        "transfer_already_pending", "A transfer of this parcel is already pending."
                    )
            if inserted is None:  # pragma: no cover - 2**-40 per attempt
                raise TransferError("transfer_ref_unavailable", "Please retry.", http_status=503)
            await repo.add_event(
                session,
                transfer_id,
                "SUBMITTED",
                principal.subject,
                correlation_id_var.get(),
                {
                    "requestSha256": request_sha,
                    "expectedOwnershipStateRef": expected_ownership_state_ref,
                },
                from_status="SUBMITTED",
                to_status="SUBMITTED",
            )
            await audit.record(
                session,
                principal,
                "TRANSFER_REQUESTED",
                "SUCCESS",
                "OWNERSHIP_TRANSFER",
                transfer_id,
                None,
                {
                    "parcelId": str(parcel_id),
                    "transferRef": transfer_ref,
                    "requestSha256": request_sha,
                },
            )
            row = await repo.get_transfer(session, transfer_id)
        assert row is not None
        logger.info("transfer_requested", transfer_id=str(transfer_id), parcel_id=str(parcel_id))
        return RequestResult(row, created=True, replayed=False)

    return await _audited(session, principal, "TRANSFER_REQUESTED", None, operation)


async def cancel_transfer(
    session: AsyncSession, principal: Principal, transfer_id: UUID, *, expected_version: int
) -> repo.TransferRow:
    """The requester may cancel before review. After approval, nothing can 'cancel' a transfer."""

    async def operation() -> repo.TransferRow:
        async with session.begin():
            transfer = await repo.get_transfer(session, transfer_id, for_update=True)
            if transfer is None or transfer.requested_by_subject != principal.subject:
                raise _not_found()
            if transfer.status == "CANCELLED":
                return transfer
            if not TRANSFER_WORKFLOW.permits("TRANSFER_CANCELLED", transfer.status):
                raise TransferError(
                    "transfer_not_cancellable",
                    "Only a transfer that is not yet under review can be cancelled.",
                    currentStatus=transfer.status,
                )
            if transfer.version != expected_version:
                raise TransferError(
                    "transfer_version_conflict",
                    "The transfer changed since it was loaded.",
                    currentVersion=transfer.version,
                )
            if not await repo.update_transfer(
                session,
                transfer_id,
                expected_version,
                status=TRANSFER_WORKFLOW.target("TRANSFER_CANCELLED"),
                cancelled_at=_now(),
                cancelled_by_subject=principal.subject,
            ):
                raise TransferError(
                    "transfer_version_conflict", "The transfer changed since it was loaded."
                )
            await repo.add_event(
                session,
                transfer_id,
                "CANCELLED",
                principal.subject,
                correlation_id_var.get(),
                {},
                from_status="SUBMITTED",
                to_status="CANCELLED",
            )
            await audit.record(
                session,
                principal,
                "TRANSFER_CANCELLED",
                "SUCCESS",
                "OWNERSHIP_TRANSFER",
                transfer_id,
                None,
                {"transferRef": transfer.transfer_ref},
            )
            row = await repo.get_transfer(session, transfer_id)
        assert row is not None
        return row

    return await _audited(session, principal, "TRANSFER_CANCELLED", transfer_id, operation)


async def citizen_transfer(
    session: AsyncSession, principal: Principal, transfer_id: UUID
) -> repo.TransferRow:
    """Object-level check: the requester, or the transferee once APPROVED. Otherwise 404."""
    async with session.begin():
        transfer = await repo.get_transfer(session, transfer_id)
        visible = transfer is not None and (
            transfer.requested_by_subject == principal.subject
            or (
                transfer.status == "APPROVED"
                and await _subject_of_person(session, transfer.to_person_id) == principal.subject
            )
        )
    if not visible or transfer is None:
        await audit.record_outside(
            session,
            principal,
            "TRANSFER_ACCESS_DENIED",
            "DENIED",
            "OWNERSHIP_TRANSFER",
            transfer_id,
            None,
            {"scope": "citizen"},
        )
        raise _not_found()
    return transfer


async def _subject_of_person(session: AsyncSession, person_id: UUID) -> str | None:
    return (
        await session.execute(
            text(
                "SELECT keycloak_subject FROM citizen_profiles WHERE person_id = CAST(:p AS uuid)"
            ),
            {"p": str(person_id)},
        )
    ).scalar_one_or_none()


# ---------------------------------------------------------------------------
# Officer review and decisions
# ---------------------------------------------------------------------------
def _separation_of_duties(
    principal: Principal, transfer: repo.TransferRow, recipient: str | None
) -> None:
    if principal.subject in (transfer.requested_by_subject, recipient):
        raise TransferError(
            "officer_forbidden",
            "You cannot decide a transfer you are a party to.",
            http_status=403,
            rule="party_cannot_decide",
        )


async def start_review(
    session: AsyncSession, principal: Principal, transfer_id: UUID, *, expected_version: int
) -> repo.TransferRow:
    async def operation() -> repo.TransferRow:
        async with session.begin():
            transfer = await repo.get_transfer(session, transfer_id, for_update=True)
            if transfer is None:
                raise _not_found()
            if transfer.status == "UNDER_REVIEW":
                return transfer
            if not TRANSFER_WORKFLOW.permits("TRANSFER_REVIEW_STARTED", transfer.status):
                raise TransferError(
                    "transfer_state_invalid",
                    f"A {transfer.status} transfer cannot be put under review.",
                    currentStatus=transfer.status,
                )
            if transfer.version != expected_version:
                raise TransferError(
                    "transfer_version_conflict",
                    "The transfer changed since it was loaded.",
                    currentVersion=transfer.version,
                )
            _separation_of_duties(
                principal, transfer, await _subject_of_person(session, transfer.to_person_id)
            )
            if not await repo.update_transfer(
                session,
                transfer_id,
                expected_version,
                status=TRANSFER_WORKFLOW.target("TRANSFER_REVIEW_STARTED"),
                review_started_at=_now(),
                review_started_by_subject=principal.subject,
            ):
                raise TransferError(
                    "transfer_version_conflict", "The transfer changed since it was loaded."
                )
            await repo.add_event(
                session,
                transfer_id,
                "REVIEW_STARTED",
                principal.subject,
                correlation_id_var.get(),
                {},
                from_status="SUBMITTED",
                to_status="UNDER_REVIEW",
            )
            await audit.record(
                session,
                principal,
                "TRANSFER_REVIEW_STARTED",
                "SUCCESS",
                "OWNERSHIP_TRANSFER",
                transfer_id,
                None,
                {"transferRef": transfer.transfer_ref},
            )
            row = await repo.get_transfer(session, transfer_id)
        assert row is not None
        return row

    return await _audited(session, principal, "TRANSFER_REVIEW_STARTED", transfer_id, operation)


@dataclass(frozen=True, slots=True)
class DecisionResult:
    transfer: repo.TransferRow
    decision: repo.DecisionRow
    replayed: bool
    process_detail: str | None = None


async def _replay_or_refuse(
    session: AsyncSession,
    principal: Principal,
    transfer: repo.TransferRow,
    decision: repo.DecisionRow,
    *,
    key: str,
    fingerprint: str,
    action: str,
) -> DecisionResult:
    if decision.idempotency_key == key:
        if decision.request_sha256 != fingerprint:
            raise TransferError(
                "idempotency_key_reused", "This Idempotency-Key was used for a different decision."
            )
        await audit.record(
            session,
            principal,
            action,
            "REPLAYED",
            "OWNERSHIP_TRANSFER",
            transfer.id,
            None,
            {"decision": decision.decision},
        )
        return DecisionResult(transfer, decision, replayed=True)
    raise TransferError(
        "transfer_already_decided",
        "This transfer has already been decided.",
        currentStatus=transfer.status,
        decision=decision.decision,
    )


async def _ledger_check(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    principal: Principal,
    transfer: repo.TransferRow,
) -> tuple[str, str | None]:
    """(registration result, previous transfer result) from the ledger, outside any transaction."""
    report = await anchoring.verify_parcel(
        session, settings, gateway, principal, transfer.parcel_id, record_audit=False
    )
    previous_result: str | None = None
    async with session.begin():
        previous = await repo.previous_approved_transfer(
            session, transfer.parcel_id, transfer.expected_ownership_state_ref
        )
    if previous is not None:
        previous_result = (
            await verify_transfer(
                session, settings, gateway, principal, previous.id, record_audit=False
            )
        ).result
    return report.result, previous_result


async def approve_transfer(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    storage: ObjectStorageService,
    principal: Principal,
    transfer_id: UUID,
    *,
    expected_version: int,
    approval_note: str | None,
    internal_note: str | None,
    key: str | None,
    process_now: bool,
) -> DecisionResult:
    """Approve and transfer ownership in ONE database transaction; anchor asynchronously."""

    async def operation() -> DecisionResult:
        clean_key = _require_key(key)
        note = _clean(approval_note)
        internal = _clean(internal_note)
        fingerprint = _fingerprint(
            {
                "decision": "APPROVED",
                "transferId": str(transfer_id),
                "expectedVersion": expected_version,
                "approvalNote": note,
                "internalNote": internal,
            }
        )
        async with session.begin():
            transfer = await repo.get_transfer(session, transfer_id)
            if transfer is None:
                raise _not_found()
            decision = await repo.find_decision(session, transfer_id)
            if decision is not None:
                return await _replay_or_refuse(
                    session,
                    principal,
                    transfer,
                    decision,
                    key=clean_key,
                    fingerprint=fingerprint,
                    action="TRANSFER_APPROVED",
                )
            recipient_subject = await _subject_of_person(session, transfer.to_person_id)
        if not TRANSFER_WORKFLOW.permits("TRANSFER_APPROVED", transfer.status):
            raise TransferError(
                "transfer_state_invalid",
                "Only a transfer under review can be approved.",
                currentStatus=transfer.status,
            )
        if transfer.version != expected_version:
            raise TransferError(
                "transfer_version_conflict",
                "The transfer changed since it was loaded. Reload it before deciding.",
                currentVersion=transfer.version,
            )
        _separation_of_duties(principal, transfer, recipient_subject)

        # Ledger checks run before the transaction: no transaction waits for Fabric.
        registration_check, previous_check = await _ledger_check(
            session, settings, gateway, principal, transfer
        )
        if registration_check in BLOCKING_RESULTS or previous_check in BLOCKING_RESULTS:
            raise TransferError(
                "transfer_integrity_mismatch",
                "The registration or ownership chain does not verify. The transfer is blocked "
                "pending investigation.",
                registrationCheck=registration_check,
                previousTransferCheck=previous_check,
            )

        approved_at = _now()
        effective = approved_at.date()
        async with session.begin():
            locked = await repo.get_transfer(session, transfer_id, for_update=True)
            assert locked is not None
            if (
                not TRANSFER_WORKFLOW.permits("TRANSFER_APPROVED", locked.status)
                or locked.version != expected_version
            ):
                decision = await repo.find_decision(session, transfer_id)
                if decision is not None:
                    return await _replay_or_refuse(
                        session,
                        principal,
                        locked,
                        decision,
                        key=clean_key,
                        fingerprint=fingerprint,
                        action="TRANSFER_APPROVED",
                    )
                raise TransferError(
                    "transfer_version_conflict",
                    "The transfer changed since it was loaded.",
                    currentStatus=locked.status,
                    currentVersion=locked.version,
                )
            await repo.lock_parcel(session, locked.parcel_id)
            ownership = await repo.parcel_ownership(session, locked.parcel_id)
            assert ownership is not None
            # Stale-owner protection: the ownership must still be exactly what was requested.
            if (
                len(ownership.current) != 1
                or ownership.current[0].id != locked.from_interest_id
                or ownership.current_state_ref != locked.expected_ownership_state_ref
            ):
                raise TransferError(
                    "transfer_stale",
                    "The ownership of this parcel changed since the transfer was requested.",
                    currentOwnershipStateRef=ownership.current_state_ref,
                    expectedOwnershipStateRef=locked.expected_ownership_state_ref,
                )
            blocking = (
                ownership_problems(ownership, locked.from_person_id)
                + await integrity_problems(session, ownership)
                + await certificate_problems(session, locked.parcel_id)
            )
            if blocking:
                raise TransferError(
                    "transfer_not_eligible",
                    "The parcel no longer meets the transfer preconditions.",
                    problems=blocking,
                )
            live = await cert_repo.find_live_certificate(session, locked.parcel_id, for_update=True)
            previous_certificate = live if live is not None and live.status == "ISSUED" else None

            await repo.ownership_share_rule_immediate(session)
            if not await repo.close_interest_for_transfer(
                session,
                interest_id=locked.from_interest_id,
                transfer_id=transfer_id,
                end_date=effective,
                subject=principal.subject,
            ):
                raise TransferError(
                    "transfer_stale", "The previous ownership is no longer current."
                )
            new_interest_id = await repo.insert_transfer_interest(
                session,
                parcel_id=locked.parcel_id,
                person_id=locked.to_person_id,
                interest_type=locked.interest_type,
                share_numerator=locked.share_numerator,
                share_denominator=locked.share_denominator,
                start_date=effective,
                transfer_id=transfer_id,
                subject=principal.subject,
            )
            decision_id = await repo.insert_decision(
                session,
                transfer_id=transfer_id,
                decision="APPROVED",
                transfer_version=locked.version,
                reason=note,
                internal_note=internal,
                registration_check=registration_check,
                previous_transfer_check=previous_check,
                decided_by_subject=principal.subject,
                decided_at=approved_at,
                idempotency_key=clean_key,
                request_sha256=fingerprint,
            )
            if not await repo.update_transfer(
                session,
                transfer_id,
                expected_version,
                status=TRANSFER_WORKFLOW.target("TRANSFER_APPROVED"),
                approved_at=approved_at,
                effective_date=effective,
                to_interest_id=new_interest_id,
                superseded_certificate_id=previous_certificate.id if previous_certificate else None,
            ):
                raise TransferError(
                    "transfer_version_conflict", "The transfer changed since it was loaded."
                )
            if previous_certificate is not None:
                if not await cert_repo.mark_superseded(
                    session, previous_certificate.id, superseded_at=approved_at
                ):  # pragma: no cover - locked above
                    raise TransferError("certificate_state_changed", "Please retry.")
                await cert_repo.add_history(
                    session,
                    previous_certificate.id,
                    "SUPERSEDED",
                    principal.subject,
                    correlation_id_var.get(),
                    {"transferId": str(transfer_id), "transferRef": locked.transfer_ref},
                )

            approved = await repo.get_transfer(session, transfer_id)
            assert approved is not None
            documents = await live_documents(session, approved)
            if documents is None:  # pragma: no cover - every fact was written above
                raise TransferError(
                    "transfer_snapshot_invalid", "The transfer cannot be anchored.", http_status=422
                )
            await repo.insert_anchor(
                session,
                transfer_id=transfer_id,
                parcel_id=locked.parcel_id,
                anchor_key=documents.anchor_key,
                anchor_schema=tc.TRANSFER_SCHEMA,
                canonical_payload=documents.canonical_payload,
                payload_sha256=documents.payload_sha256,
                ownership_state_canonical=documents.ownership_state_canonical,
                ownership_state_sha256=documents.ownership_state_sha256,
                ledger_input=documents.ledger_input_json,
                ledger_input_sha256=sha256_hex(documents.ledger_input_json),
                channel_name=settings.fabric_channel,
                chaincode_name=settings.fabric_chaincode,
                requested_by_subject=principal.subject,
                correlation_id=correlation_id_var.get(),
            )
            correlation = correlation_id_var.get()
            facts = {"transferRef": locked.transfer_ref, "parcelId": str(locked.parcel_id)}
            await repo.add_event(
                session,
                transfer_id,
                "APPROVED",
                principal.subject,
                correlation,
                {**facts, "decisionId": str(decision_id), "registrationCheck": registration_check},
                from_status="UNDER_REVIEW",
                to_status="APPROVED",
            )
            await repo.add_event(
                session,
                transfer_id,
                "PREVIOUS_OWNERSHIP_CLOSED",
                principal.subject,
                correlation,
                {"interestId": str(locked.from_interest_id), "endDate": effective.isoformat()},
            )
            await repo.add_event(
                session,
                transfer_id,
                "NEW_OWNERSHIP_CREATED",
                principal.subject,
                correlation,
                {"interestId": str(new_interest_id), "startDate": effective.isoformat()},
            )
            if previous_certificate is not None:
                await repo.add_event(
                    session,
                    transfer_id,
                    "CERTIFICATE_SUPERSEDED",
                    principal.subject,
                    correlation,
                    {
                        "certificateId": str(previous_certificate.id),
                        "certificateNumber": previous_certificate.certificate_number,
                    },
                )
            await repo.add_event(
                session,
                transfer_id,
                "ANCHOR_REQUESTED",
                principal.subject,
                correlation,
                {"anchorKey": documents.anchor_key, "payloadSha256": documents.payload_sha256},
            )
            await audit.record(
                session,
                principal,
                "TRANSFER_APPROVED",
                "SUCCESS",
                "OWNERSHIP_TRANSFER",
                transfer_id,
                None,
                {**facts, "decisionId": str(decision_id), "registrationCheck": registration_check},
            )
            await audit.record(
                session,
                principal,
                "OWNERSHIP_CLOSED",
                "SUCCESS",
                "OWNERSHIP",
                locked.from_interest_id,
                None,
                {**facts, "endReason": "TRANSFER"},
            )
            await audit.record(
                session,
                principal,
                "OWNERSHIP_CREATED",
                "SUCCESS",
                "OWNERSHIP",
                new_interest_id,
                None,
                {**facts, "share": f"{locked.share_numerator}/{locked.share_denominator}"},
            )
            if previous_certificate is not None:
                await audit.record(
                    session,
                    principal,
                    "CERTIFICATE_SUPERSEDED",
                    "SUCCESS",
                    "CERTIFICATE",
                    previous_certificate.id,
                    previous_certificate.registration_application_id,
                    facts,
                )
            await audit.record(
                session,
                principal,
                "TRANSFER_ANCHOR_REQUESTED",
                "SUCCESS",
                "OWNERSHIP_TRANSFER",
                transfer_id,
                None,
                {"anchorKey": documents.anchor_key},
            )
            stored = await repo.find_decision(session, transfer_id)
            assert stored is not None
        logger.info("transfer_approved", transfer_id=str(transfer_id), subject=principal.subject)

        detail: str | None = None
        if process_now and settings.fabric_enabled:
            detail = await _process_after_approval(
                session, settings, gateway, storage, principal, transfer_id
            )
        async with session.begin():
            final = await repo.get_transfer(session, transfer_id)
        assert final is not None
        return DecisionResult(final, stored, replayed=False, process_detail=detail)

    return await _audited(session, principal, "TRANSFER_APPROVED", transfer_id, operation)


async def _process_after_approval(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    storage: ObjectStorageService,
    principal: Principal,
    transfer_id: UUID,
) -> str:
    """Inline best effort; anything left over is completed by the worker."""
    outcome = await process_now_for(session, settings, gateway, principal, transfer_id)
    if outcome is None:
        return "Queued: the anchoring worker is processing the transfer."
    if outcome.status != "ANCHORED":
        return f"Transfer anchor {outcome.status}: {outcome.detail}"
    try:
        completion = await complete_transfer(
            session, settings, gateway, storage, principal, transfer_id, process_now=True
        )
    except DomainError as exc:
        logger.warning("transfer_completion_deferred", code=exc.code)
        return f"Transfer anchored; replacement certificate deferred ({exc.code})."
    return f"Transfer anchored; replacement certificate {completion.status}."


async def reject_transfer(
    session: AsyncSession,
    principal: Principal,
    transfer_id: UUID,
    *,
    expected_version: int,
    reason: str | None,
    internal_note: str | None,
    key: str | None,
) -> DecisionResult:
    """Reject: ownership, certificates and the ledger are untouched."""

    async def operation() -> DecisionResult:
        clean_key = _require_key(key)
        clean_reason = _clean(reason)
        internal = _clean(internal_note)
        if clean_reason is None:
            raise TransferError(
                "reason_required", "A reason is required to reject a transfer.", http_status=422
            )
        fingerprint = _fingerprint(
            {
                "decision": "REJECTED",
                "transferId": str(transfer_id),
                "expectedVersion": expected_version,
                "reason": clean_reason,
                "internalNote": internal,
            }
        )
        async with session.begin():
            transfer = await repo.get_transfer(session, transfer_id, for_update=True)
            if transfer is None:
                raise _not_found()
            decision = await repo.find_decision(session, transfer_id)
            if decision is not None:
                return await _replay_or_refuse(
                    session,
                    principal,
                    transfer,
                    decision,
                    key=clean_key,
                    fingerprint=fingerprint,
                    action="TRANSFER_REJECTED",
                )
            if not TRANSFER_WORKFLOW.permits("TRANSFER_REJECTED", transfer.status):
                raise TransferError(
                    "transfer_state_invalid",
                    f"A {transfer.status} transfer cannot be rejected.",
                    currentStatus=transfer.status,
                )
            if transfer.version != expected_version:
                raise TransferError(
                    "transfer_version_conflict",
                    "The transfer changed since it was loaded.",
                    currentVersion=transfer.version,
                )
            _separation_of_duties(
                principal, transfer, await _subject_of_person(session, transfer.to_person_id)
            )
            decided_at = _now()
            await repo.insert_decision(
                session,
                transfer_id=transfer_id,
                decision="REJECTED",
                transfer_version=transfer.version,
                reason=clean_reason,
                internal_note=internal,
                registration_check=None,
                previous_transfer_check=None,
                decided_by_subject=principal.subject,
                decided_at=decided_at,
                idempotency_key=clean_key,
                request_sha256=fingerprint,
            )
            if not await repo.update_transfer(
                session,
                transfer_id,
                expected_version,
                status=TRANSFER_WORKFLOW.target("TRANSFER_REJECTED"),
                rejected_at=decided_at,
            ):
                raise TransferError(
                    "transfer_version_conflict", "The transfer changed since it was loaded."
                )
            await repo.add_event(
                session,
                transfer_id,
                "REJECTED",
                principal.subject,
                correlation_id_var.get(),
                {},
                from_status=transfer.status,
                to_status="REJECTED",
            )
            await audit.record(
                session,
                principal,
                "TRANSFER_REJECTED",
                "SUCCESS",
                "OWNERSHIP_TRANSFER",
                transfer_id,
                None,
                {"transferRef": transfer.transfer_ref, "fromStatus": transfer.status},
            )
            final = await repo.get_transfer(session, transfer_id)
            stored = await repo.find_decision(session, transfer_id)
        assert final is not None and stored is not None
        return DecisionResult(final, stored, replayed=False)

    return await _audited(session, principal, "TRANSFER_REJECTED", transfer_id, operation)


# ---------------------------------------------------------------------------
# Canonical documents from live PostgreSQL state
# ---------------------------------------------------------------------------
async def live_documents(
    session: AsyncSession, transfer: repo.TransferRow
) -> tc.TransferDocuments | None:
    """Rebuild the canonical transfer documents from the authoritative tables."""
    if transfer.status != "APPROVED" or transfer.to_interest_id is None:
        return None
    assert transfer.approved_at is not None and transfer.effective_date is not None
    decision = await repo.find_decision(session, transfer.id)
    new_interest = await repo.get_interest(session, transfer.to_interest_id)
    ownership = await repo.parcel_ownership(session, transfer.parcel_id)
    if (
        decision is None
        or new_interest is None
        or ownership is None
        or ownership.registration_anchor_key is None
        or ownership.registration_payload_sha256 is None
        or new_interest.person_id is None
    ):
        return None
    try:
        return tc.build_transfer_documents(
            tc.TransferFacts(
                transfer_id=transfer.id,
                transfer_ref=transfer.transfer_ref,
                parcel_id=transfer.parcel_id,
                parcel_ref=transfer.parcel_ref,
                registration_anchor_key=ownership.registration_anchor_key,
                registration_payload_hash=ownership.registration_payload_sha256,
                previous_ownership_state_ref=transfer.expected_ownership_state_ref,
                previous_interest_id=transfer.from_interest_id,
                new_interest_id=new_interest.id,
                new_party_type=new_interest.party_type,
                new_party_id=new_interest.person_id,
                interest_type=new_interest.interest_type,
                share_numerator=new_interest.share_numerator,
                share_denominator=new_interest.share_denominator,
                new_interest_start_date=new_interest.start_date,
                previous_certificate_id=transfer.superseded_certificate_id,
                decision_id=decision.id,
                request_sha256=transfer.request_sha256,
                approved_at=transfer.approved_at,
                effective_date=transfer.effective_date,
            )
        )
    except CanonicalizationError:
        return None


def _snapshot_consistent(anchor: repo.TransferAnchorRow, live: tc.TransferDocuments) -> bool:
    return (
        sha256_hex(anchor.canonical_payload) == anchor.payload_sha256
        and sha256_hex(anchor.ownership_state_canonical) == anchor.ownership_state_sha256
        and sha256_hex(anchor.ledger_input) == anchor.ledger_input_sha256
        and live.payload_sha256 == anchor.payload_sha256
        and live.ownership_state_sha256 == anchor.ownership_state_sha256
        and live.ledger_input == anchor.ledger_input_dict
    )


# ---------------------------------------------------------------------------
# Ledger delivery (worker, or inline after an approval)
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class ProcessOutcome:
    anchor_id: UUID
    status: str
    detail: str


async def _mark_anchored(
    session: AsyncSession,
    gateway: BlockchainGateway,
    anchor: repo.TransferAnchorRow,
    worker_id: str,
    record: LedgerTransfer,
    block_number: int | None,
    via: str,
) -> None:
    if block_number is None:
        try:
            block_number = (await gateway.lookup_transaction(record.tx_id)).block_number
        except GatewayError as exc:
            # Recorded as unknown, never guessed.
            logger.warning("transfer_block_lookup_failed", classification=exc.classification)
    actor = _actor_for(worker_id)
    async with session.begin():
        if not await repo.update_anchor(
            session,
            anchor.id,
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
            logger.warning("transfer_anchor_lease_lost", anchor_id=str(anchor.id))
            return
        facts = {
            "anchorKey": anchor.anchor_key,
            "fabricTxId": record.tx_id,
            "blockNumber": block_number,
            "via": via,
        }
        await repo.add_event(
            session, anchor.transfer_id, "ANCHORED", actor.subject, correlation_id_var.get(), facts
        )
        await audit.record(
            session,
            actor,
            "TRANSFER_ANCHORED",
            "SUCCESS",
            "OWNERSHIP_TRANSFER",
            anchor.transfer_id,
            None,
            {**facts, "channel": anchor.channel_name, "chaincode": anchor.chaincode_name},
        )
    logger.info("transfer_anchor_confirmed", anchor_id=str(anchor.id), via=via)


async def _fail(
    session: AsyncSession,
    settings: Settings,
    anchor: repo.TransferAnchorRow,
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
        next_at = _now() + timedelta(seconds=anchoring.backoff_seconds(settings, attempt_no))
    actor = _actor_for(worker_id)
    async with session.begin():
        if not await repo.update_anchor(
            session,
            anchor.id,
            worker_id,
            status=new_status,
            next_attempt_at=next_at,
            last_error_class=error_class,
            last_error_detail=error.detail or error.classification,
            last_error_at=_now(),
            locked_until=None,
            locked_by=None,
        ):
            logger.warning("transfer_anchor_lease_lost", anchor_id=str(anchor.id))
            return anchor.status
        event = (
            "ANCHOR_CONFLICT"
            if new_status == "FAILED_PERMANENT" and error_class in UNRECOVERABLE_CLASSES
            else "ANCHOR_FAILED"
        )
        await repo.add_event(
            session,
            anchor.transfer_id,
            event,
            actor.subject,
            correlation_id_var.get(),
            {
                "attempt": attempt_no,
                "errorClass": error_class,
                "submitted": error.submitted,
                "toStatus": new_status,
            },
        )
        await audit.record(
            session,
            actor,
            "TRANSFER_ANCHOR_ATTEMPT_FAILED",
            "FAILED",
            "OWNERSHIP_TRANSFER",
            anchor.transfer_id,
            None,
            {
                "attempt": attempt_no,
                "errorClass": error_class,
                "submitted": error.submitted,
                "toStatus": new_status,
            },
        )
    logger.warning(
        "transfer_anchor_attempt_failed",
        anchor_id=str(anchor.id),
        attempt=attempt_no,
        classification=error.classification,
        submitted=error.submitted,
        to_status=new_status,
    )
    return new_status


async def process_claimed_anchor(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    anchor: repo.TransferAnchorRow,
    worker_id: str,
) -> ProcessOutcome:
    """One reconcile-first attempt for a leased transfer anchor.

    Never holds a database transaction across a ledger call. A lost response
    or a crash after commit is found by the next attempt's reconciliation on
    the deterministic key ``xfer:v1:<transfer_id>``; it is never submitted as a
    second logical transfer.
    """
    attempt_no = anchor.attempt_count + 1
    correlation = correlation_id_var.get()
    expected = anchor.ledger_input_dict
    if (
        sha256_hex(anchor.ledger_input) != anchor.ledger_input_sha256
        or sha256_hex(anchor.canonical_payload) != anchor.payload_sha256
        or set(expected) != set(tc.TRANSFER_INPUT_FIELDS)
        or expected.get("payloadHash") != anchor.payload_sha256
    ):
        error = GatewayError(
            "SNAPSHOT_INVALID", retryable=False, submitted="NO", detail="snapshot hash mismatch"
        )
        return ProcessOutcome(
            anchor.id,
            await _fail(session, settings, anchor, worker_id, attempt_no, error),
            "snapshot invalid",
        )

    async with session.begin():
        await repo.abandon_open_attempts(session, anchor.id)
        await repo.update_anchor(session, anchor.id, worker_id, attempt_count=attempt_no)
        reconcile_id = await repo.insert_attempt(
            session,
            anchor=anchor,
            attempt_no=attempt_no,
            operation="RECONCILE",
            function=tc.FUNCTION_GET_TRANSFER,
            worker_id=worker_id,
            correlation_id=correlation,
        )

    # 1. Reconcile: the ledger is asked first, every time.
    try:
        found = await gateway.get_transfer(anchor.anchor_key)
    except GatewayError as exc:
        async with session.begin():
            await anchor_repo.finish_attempt(
                session,
                reconcile_id,
                outcome="FAILED",
                error_class=exc.classification,
                error_submitted=exc.submitted,
                error_detail=exc.detail,
            )
        return ProcessOutcome(
            anchor.id,
            await _fail(session, settings, anchor, worker_id, attempt_no, exc),
            f"reconcile failed: {exc.classification}",
        )
    if found is not None:
        if found.input_fields(tc.TRANSFER_INPUT_FIELDS) == expected:
            async with session.begin():
                await anchor_repo.finish_attempt(
                    session, reconcile_id, outcome="FOUND_ON_LEDGER", fabric_tx_id=found.tx_id
                )
            await _mark_anchored(session, gateway, anchor, worker_id, found, None, "reconcile")
            return ProcessOutcome(anchor.id, "ANCHORED", "found on ledger")
        # Never overwritten and never "repaired" in PostgreSQL: investigate.
        conflict = GatewayError(
            "ANCHOR_CONFLICT",
            retryable=False,
            submitted="NO",
            detail="the ledger holds different content under this transfer key",
        )
        async with session.begin():
            await anchor_repo.finish_attempt(
                session,
                reconcile_id,
                outcome="CONFLICT",
                fabric_tx_id=found.tx_id,
                error_class="ANCHOR_CONFLICT",
                error_submitted="NO",
                error_detail=conflict.detail,
            )
        return ProcessOutcome(
            anchor.id,
            await _fail(session, settings, anchor, worker_id, attempt_no, conflict),
            "ledger conflict",
        )

    # 2. Not on the ledger: record the intent durably, then submit.
    async with session.begin():
        await anchor_repo.finish_attempt(session, reconcile_id, outcome="NOT_ON_LEDGER")
        if not await repo.update_anchor(
            session,
            anchor.id,
            worker_id,
            status="SUBMITTED",
            submitted_at=_now(),
            locked_until=_now() + timedelta(seconds=settings.anchor_lease_seconds),
        ):
            return ProcessOutcome(anchor.id, anchor.status, "lease lost before submit")
        submit_id = await repo.insert_attempt(
            session,
            anchor=anchor,
            attempt_no=attempt_no,
            operation="SUBMIT",
            function=tc.FUNCTION_ANCHOR_TRANSFER,
            worker_id=worker_id,
            correlation_id=correlation,
        )
    try:
        result = await gateway.submit_transfer(canonical_json(expected))
    except GatewayError as exc:
        async with session.begin():
            await anchor_repo.finish_attempt(
                session,
                submit_id,
                outcome="FAILED",
                fabric_tx_id=exc.transaction_id,
                error_class=exc.classification,
                error_submitted=exc.submitted,
                error_detail=exc.detail,
            )
        return ProcessOutcome(
            anchor.id,
            await _fail(session, settings, anchor, worker_id, attempt_no, exc),
            f"submit failed: {exc.classification}",
        )
    if result.record.input_fields(tc.TRANSFER_INPUT_FIELDS) != expected:  # pragma: no cover
        conflict = GatewayError(
            "ANCHOR_CONFLICT",
            retryable=False,
            submitted="YES",
            detail="ledger returned other content",
        )
        async with session.begin():
            await anchor_repo.finish_attempt(
                session,
                submit_id,
                outcome="CONFLICT",
                fabric_tx_id=result.transaction_id,
                error_class="ANCHOR_CONFLICT",
                error_submitted="YES",
                error_detail=conflict.detail,
            )
        return ProcessOutcome(
            anchor.id,
            await _fail(session, settings, anchor, worker_id, attempt_no, conflict),
            "ledger conflict",
        )
    async with session.begin():
        await anchor_repo.finish_attempt(
            session,
            submit_id,
            outcome="ALREADY_ANCHORED" if result.outcome == "ALREADY_ANCHORED" else "COMMITTED",
            fabric_tx_id=result.transaction_id,
            block_number=result.block_number,
            validation_code=result.validation_code,
        )
    block = result.block_number if result.record.tx_id == result.transaction_id else None
    await _mark_anchored(session, gateway, anchor, worker_id, result.record, block, "submit")
    return ProcessOutcome(anchor.id, "ANCHORED", result.outcome)


async def process_now_for(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    principal: Principal,
    transfer_id: UUID,
) -> ProcessOutcome | None:
    """Attempt delivery inline for an officer request, if no worker holds the anchor."""
    async with session.begin():
        anchor = await repo.find_anchor(session, transfer_id)
        if anchor is None:
            return None
        if anchor.status == "ANCHORED":
            return ProcessOutcome(anchor.id, "ANCHORED", "already anchored")
        claimed = await repo.claim_anchor(
            session,
            worker_id=f"user:{principal.subject}",
            lease_seconds=settings.anchor_lease_seconds,
            anchor_id=anchor.id,
        )
    if claimed is None:
        return None
    return await process_claimed_anchor(
        session, settings, gateway, claimed, f"user:{principal.subject}"
    )


async def retry_anchor(
    session: AsyncSession, principal: Principal, transfer_id: UUID
) -> repo.TransferAnchorRow:
    """Re-queue a FAILED_* transfer anchor (explicit officer/administrator action)."""

    async def operation() -> repo.TransferAnchorRow:
        async with session.begin():
            anchor = await repo.find_anchor(session, transfer_id, for_update=True)
            if anchor is None:
                raise TransferError(
                    "transfer_anchor_not_found",
                    "This transfer has no ledger anchor.",
                    http_status=404,
                )
            if anchor.status not in ("FAILED_RETRYABLE", "FAILED_PERMANENT"):
                raise TransferError(
                    "transfer_anchor_not_retryable",
                    "This transfer anchor is not retryable.",
                    currentStatus=anchor.status,
                )
            await repo.update_anchor(
                session,
                anchor.id,
                None,
                status="PENDING",
                next_attempt_at=_now(),
                locked_until=None,
                locked_by=None,
            )
            await repo.add_event(
                session,
                transfer_id,
                "ANCHOR_RETRY_REQUESTED",
                principal.subject,
                correlation_id_var.get(),
                {"fromStatus": anchor.status, "lastErrorClass": anchor.last_error_class},
            )
            await audit.record(
                session,
                principal,
                "TRANSFER_ANCHOR_RETRY_REQUESTED",
                "SUCCESS",
                "OWNERSHIP_TRANSFER",
                transfer_id,
                None,
                {"fromStatus": anchor.status, "lastErrorClass": anchor.last_error_class},
            )
            final = await repo.find_anchor(session, transfer_id)
        assert final is not None
        return final

    return await _audited(
        session, principal, "TRANSFER_ANCHOR_RETRY_REQUESTED", transfer_id, operation
    )


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class TransferVerificationReport:
    result: TransferVerificationResult
    transfer_id: UUID
    anchor_key: str | None
    expected_payload_sha256: str | None
    recomputed_payload_sha256: str | None
    ledger_payload_sha256: str | None
    fabric_tx_id: str | None
    block_number: int | None
    checks: dict[str, bool | None]
    detail: str
    verified_at: datetime


async def verify_transfer(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    principal: Principal,
    transfer_id: UUID,
    *,
    record_audit: bool = True,
) -> TransferVerificationReport:
    """Rebuild the canonical transfer from PostgreSQL, hash it and compare with the ledger.

    Read-only towards both stores: a MISMATCH is reported and recorded, never
    repaired in either direction.
    """
    async with session.begin():
        transfer = await repo.get_transfer(session, transfer_id)
        if transfer is None:
            raise _not_found()
        anchor = await repo.find_anchor(session, transfer_id)
        live = await live_documents(session, transfer)
    checks: dict[str, bool | None] = {
        "snapshotSelfConsistent": None,
        "liveMatchesSnapshot": None,
        "ledgerMatchesSnapshot": None,
        "previousCertificateSuperseded": None,
    }
    ledger: LedgerTransfer | None = None
    result: TransferVerificationResult
    detail: str
    if anchor is None or anchor.status != "ANCHORED":
        result, detail = "NOT_ANCHORED", "No confirmed ledger anchor exists for this transfer yet."
    else:
        checks["snapshotSelfConsistent"] = (
            sha256_hex(anchor.canonical_payload) == anchor.payload_sha256
            and sha256_hex(anchor.ownership_state_canonical) == anchor.ownership_state_sha256
            and sha256_hex(anchor.ledger_input) == anchor.ledger_input_sha256
        )
        checks["liveMatchesSnapshot"] = live is not None and _snapshot_consistent(anchor, live)
        try:
            ledger = await gateway.get_transfer(anchor.anchor_key)
            certificate = (
                await gateway.get_certificate(f"cert:v1:{transfer.superseded_certificate_id}")
                if transfer.superseded_certificate_id is not None
                else None
            )
        except GatewayError as exc:
            result = "LEDGER_UNAVAILABLE"
            detail = f"The ledger could not be read ({exc.classification}). Nothing was changed."
        else:
            if ledger is None:
                result = "ANCHOR_NOT_FOUND"
                detail = "The database records a transfer anchor, but the ledger has none."
            else:
                checks["ledgerMatchesSnapshot"] = (
                    ledger.input_fields(tc.TRANSFER_INPUT_FIELDS) == anchor.ledger_input_dict
                    and ledger.tx_id == anchor.fabric_tx_id
                )
                if transfer.superseded_certificate_id is not None:
                    checks["previousCertificateSuperseded"] = (
                        certificate is not None
                        and certificate.superseded_by_transfer_key == anchor.anchor_key
                    )
                else:
                    checks.pop("previousCertificateSuperseded")
                if all(v is True for v in checks.values()):
                    result = "MATCH"
                    detail = "Live transfer state, anchoring snapshot and ledger record agree."
                else:
                    result = "MISMATCH"
                    detail = "Integrity check failed: " + ", ".join(
                        sorted(k for k, v in checks.items() if v is not True)
                    )
    report = TransferVerificationReport(
        result=result,
        transfer_id=transfer_id,
        anchor_key=anchor.anchor_key if anchor else None,
        expected_payload_sha256=anchor.payload_sha256 if anchor else None,
        recomputed_payload_sha256=live.payload_sha256 if live else None,
        ledger_payload_sha256=str(ledger.raw.get("payloadHash")) if ledger else None,
        fabric_tx_id=anchor.fabric_tx_id if anchor else None,
        block_number=anchor.block_number if anchor else None,
        checks=checks,
        detail=detail,
        verified_at=_now(),
    )
    if result == "MISMATCH" or record_audit:
        async with session.begin():
            if result == "MISMATCH" and await repo.last_event_type(session, transfer_id) != (
                "VERIFICATION_MISMATCH"
            ):
                await repo.add_event(
                    session,
                    transfer_id,
                    "VERIFICATION_MISMATCH",
                    principal.subject,
                    correlation_id_var.get(),
                    {"failedChecks": sorted(k for k, v in checks.items() if v is False)},
                )
            if record_audit or result == "MISMATCH":
                await audit.record(
                    session,
                    principal,
                    "TRANSFER_VERIFICATION_PERFORMED",
                    "SUCCESS" if result in ("MATCH", "NOT_ANCHORED") else "FAILED",
                    "OWNERSHIP_TRANSFER",
                    transfer_id,
                    None,
                    {
                        "result": result,
                        "failedChecks": sorted(k for k, v in checks.items() if v is False),
                    },
                )
        if result == "MISMATCH":
            logger.warning("transfer_verification_mismatch", transfer_id=str(transfer_id))
    return report


# ---------------------------------------------------------------------------
# Replacement certificate (the established M8 pipeline, context TRANSFER)
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class CompletionResult:
    #: ISSUED | PENDING_ANCHOR | PREPARING | WAITING_FOR_TRANSFER_ANCHOR |
    #: TRANSFER_VERIFICATION_<RESULT> | REGISTRATION_VERIFICATION_<RESULT>
    status: str
    certificate: cert_repo.CertificateRow | None


def replacement_key_for(transfer_id: UUID) -> str:
    return f"xfer-cert-{transfer_id}"


async def complete_transfer(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    storage: ObjectStorageService,
    principal: Principal,
    transfer_id: UUID,
    *,
    key: str | None = None,
    process_now: bool = False,
) -> CompletionResult:
    """Issue the replacement certificate once the transfer anchor verifies MATCH.

    Idempotent: the automatic key is derived from the transfer, so the worker
    and an officer converge on one certificate. Never issues a certificate for
    a transfer that is not ANCHORED and verified MATCH.
    """
    async with session.begin():
        transfer = await repo.get_transfer(session, transfer_id)
        if transfer is None:
            raise _not_found()
        anchor = await repo.find_anchor(session, transfer_id)
        existing = await cert_repo.find_for_transfer(session, transfer_id)
        previous_number = None
        if transfer.superseded_certificate_id is not None:
            previous = await cert_repo.get_certificate(session, transfer.superseded_certificate_id)
            previous_number = previous.certificate_number if previous else None
    if transfer.status != "APPROVED":
        raise TransferError(
            "transfer_not_approved",
            "A replacement certificate follows an approved transfer only.",
            currentStatus=transfer.status,
        )
    if anchor is None or anchor.status != "ANCHORED":
        return CompletionResult("WAITING_FOR_TRANSFER_ANCHOR", None)
    clean_key = _require_key(key) if key is not None else replacement_key_for(transfer_id)
    live = next(
        (c for c in existing if c.status in ("PREPARING", "PENDING_ANCHOR", "ISSUED")), None
    )
    certificate = live
    if certificate is None:
        report = await verify_transfer(
            session, settings, gateway, principal, transfer_id, record_audit=False
        )
        if report.result != "MATCH":
            return CompletionResult(f"TRANSFER_VERIFICATION_{report.result}", None)
        registration = await anchoring.verify_parcel(
            session, settings, gateway, principal, transfer.parcel_id, record_audit=False
        )
        if registration.result != "MATCH":
            return CompletionResult(f"REGISTRATION_VERIFICATION_{registration.result}", None)
        assert transfer.effective_date is not None and transfer.approved_at is not None
        replacement = cert_service.ReplacementContext(
            transfer_id=transfer.id,
            transfer_ref=transfer.transfer_ref,
            transfer_anchor_key=anchor.anchor_key,
            ownership_state_ref=transfer.to_ownership_state_ref,
            effective_date=transfer.effective_date,
            approved_at=transfer.approved_at,
            supersedes_certificate_id=transfer.superseded_certificate_id,
            previous_certificate_number=previous_number,
        )
        fingerprint = cert_service._fingerprint(
            {
                "parcelId": str(transfer.parcel_id),
                "context": "TRANSFER",
                "transferId": str(transfer.id),
            }
        )
        async with session.begin():
            by_key = await cert_repo.find_by_idempotency_key(session, transfer.parcel_id, clean_key)
        if by_key is not None and by_key.request_sha256 != fingerprint:
            raise TransferError(
                "idempotency_key_reused", "This Idempotency-Key was used for a different request."
            )
        certificate, created = await cert_service._prepare(
            session, settings, principal, transfer.parcel_id, clean_key, fingerprint, replacement
        )
        if certificate.transfer_id != transfer.id:
            raise TransferError(
                "certificate_already_exists",
                "Another live certificate exists for this parcel.",
                certificateId=str(certificate.id),
            )
        if created:
            async with session.begin():
                await repo.add_event(
                    session,
                    transfer_id,
                    "REPLACEMENT_REQUESTED",
                    principal.subject,
                    correlation_id_var.get(),
                    {
                        "certificateId": str(certificate.id),
                        "certificateNumber": certificate.certificate_number,
                        "transferVerification": report.result,
                    },
                )
                await audit.record(
                    session,
                    principal,
                    "TRANSFER_REPLACEMENT_CERTIFICATE_REQUESTED",
                    "SUCCESS",
                    "OWNERSHIP_TRANSFER",
                    transfer_id,
                    None,
                    {"certificateId": str(certificate.id)},
                )
    if certificate.status == "PREPARING":
        certificate = await cert_service._store_artefact(
            session, settings, storage, principal, certificate
        )
    if process_now and settings.fabric_enabled and certificate.status == "PENDING_ANCHOR":
        await cert_service.process_now_for(
            session, settings, gateway, principal, certificate.id, "ISSUE"
        )
    async with session.begin():
        final = await cert_repo.get_certificate(session, certificate.id)
    assert final is not None
    return CompletionResult(final.status, final)


# ---------------------------------------------------------------------------
# Plain-language citizen labels (no ledger jargon, no identifiers)
# ---------------------------------------------------------------------------
STATUS_LABELS = {
    "SUBMITTED": "Submitted - waiting for an officer",
    "UNDER_REVIEW": "Under officer review",
    "APPROVED": "Approved - ownership transferred in the prototype registry",
    "REJECTED": "Rejected by the registry office",
    "CANCELLED": "Cancelled",
}


def citizen_status_label(status_: str) -> str:
    return STATUS_LABELS.get(status_, "Status unavailable")


def citizen_integrity_label(anchor: repo.TransferAnchorRow | None) -> str:
    if anchor is None:
        return "Integrity record not yet created"
    return anchoring.citizen_ledger_label(anchor.status)


def citizen_certificate_label(certificates: list[cert_repo.CertificateRow]) -> str:
    live = next((c for c in certificates if c.status == "ISSUED"), None)
    if live is not None:
        return "Replacement certificate issued"
    if any(c.status in ("PREPARING", "PENDING_ANCHOR") for c in certificates):
        return "Replacement certificate in progress"
    return "Replacement certificate not yet issued"
