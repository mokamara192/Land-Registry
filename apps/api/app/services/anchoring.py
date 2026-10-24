"""PR1-M7 registration anchoring: snapshot, state machine, reconciliation, verify.

PostgreSQL/PostGIS is the system of record. A parcel is REGISTERED before and
independently of anchoring; nothing here can roll a registration back. The
ledger is integrity evidence only, and nothing read from it is ever written
back into the registration itself.

Ledger states (``parcels.ledger_status`` mirrors ``registration_anchors.status``)::

    NOT_ANCHORED --request/discovery--> PENDING
    PENDING          --> SUBMITTED | ANCHORED (found on ledger) | FAILED_*
    SUBMITTED        --> ANCHORED | FAILED_RETRYABLE | FAILED_PERMANENT
    FAILED_RETRYABLE --> SUBMITTED | ANCHORED | FAILED_PERMANENT | PENDING (retry request)
    FAILED_PERMANENT --> PENDING (explicit officer/admin retry only)
    ANCHORED         --> (terminal)

Every attempt RECONCILES FIRST: it asks the ledger for the anchor's business key
before submitting. A timeout is never treated as failure, because a lost
response may belong to a committed transaction; the next attempt finds it.

PROTOTYPE: anchoring has no legal effect. LEGAL VALIDATION REQUIRED before any
ledger evidence is relied on outside this prototype.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.blockchain.canonical import (
    ANCHOR_SCHEMA,
    AnchorDocuments,
    CanonicalizationError,
    build_anchor_documents,
    canonical_json,
    sha256_hex,
)
from app.blockchain.gateway import BlockchainGateway, GatewayError, LedgerAnchor
from app.core.config import Settings
from app.core.errors import DomainError
from app.core.logging import correlation_id_var, get_logger
from app.core.security import Principal
from app.repositories import anchoring as repo
from app.services import audit

logger = get_logger(__name__)

LEDGER_STATES = (
    "NOT_ANCHORED",
    "PENDING",
    "SUBMITTED",
    "ANCHORED",
    "FAILED_RETRYABLE",
    "FAILED_PERMANENT",
)
FUNCTION_SUBMIT = "AnchorRegistration"
FUNCTION_RECONCILE = "GetRegistrationAnchor"

SYSTEM_WORKER = Principal(
    subject="system:anchor-worker",
    username="anchor-worker",
    email=None,
    roles=frozenset({"system"}),
    client_id="sl-dlrbvp-anchor-worker",
)

VerificationResult = Literal[
    "MATCH", "MISMATCH", "NOT_ANCHORED", "LEDGER_UNAVAILABLE", "ANCHOR_NOT_FOUND"
]


class AnchoringError(DomainError):
    code = "anchoring_error"
    http_status = status.HTTP_409_CONFLICT

    def __init__(self, code: str, message: str, *, http_status: int = 409, **details: Any) -> None:
        self.code = code
        self.http_status = http_status
        super().__init__(message, details=details or None)


def backoff_seconds(settings: Settings, attempt_no: int) -> float:
    """Bounded exponential backoff, no jitter: base * 2**(n-1), capped."""
    exponent = max(0, attempt_no - 1)
    return float(
        min(settings.anchor_retry_cap_seconds, settings.anchor_retry_base_seconds * 2**exponent)
    )


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# Snapshot
# ---------------------------------------------------------------------------
async def build_documents(session: AsyncSession, parcel_id: UUID) -> AnchorDocuments | None:
    facts = await repo.registration_facts(session, parcel_id)
    if facts is None:
        return None
    return build_anchor_documents(facts)


async def ensure_snapshot(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    parcel_id: UUID,
) -> tuple[repo.AnchorRow, bool]:
    """Create the immutable anchoring snapshot if absent. Caller owns the transaction.

    Returns (anchor, created). Idempotent: concurrent callers converge on one
    row through the unique business key.
    """
    existing = await repo.find_anchor_for_parcel(session, parcel_id)
    if existing is not None:
        return existing, False
    try:
        documents = await build_documents(session, parcel_id)
    except CanonicalizationError as exc:
        raise AnchoringError(
            "anchor_snapshot_invalid",
            "The registration cannot be represented as a canonical anchor.",
            http_status=422,
        ) from exc
    if documents is None:
        raise AnchoringError(
            "parcel_not_registered",
            "Only a REGISTERED parcel with an approved registration decision can be anchored.",
        )
    facts_decision = UUID(documents.ledger_input["registrationRef"])
    inserted = await repo.insert_anchor(
        session,
        anchor_key=documents.anchor_id,
        anchor_schema=ANCHOR_SCHEMA,
        parcel_id=parcel_id,
        registration_decision_id=facts_decision,
        registration_application_id=UUID(
            _payload_field(documents.canonical_payload, "registrationApplicationId")
        ),
        ownership_state_ref=documents.ownership_state_ref,
        canonical_payload=documents.canonical_payload,
        ownership_state_canonical=documents.ownership_state_canonical,
        payload_sha256=documents.payload_sha256,
        geometry_sha256=documents.geometry_sha256,
        ownership_state_sha256=documents.ownership_state_sha256,
        ledger_input=documents.ledger_input_json,
        channel_name=settings.fabric_channel,
        chaincode_name=settings.fabric_chaincode,
        requested_by_subject=principal.subject,
        correlation_id=correlation_id_var.get(),
    )
    anchor = await repo.find_anchor_for_parcel(session, parcel_id)
    if anchor is None:  # pragma: no cover - the insert or a concurrent one must exist
        raise AnchoringError("anchor_snapshot_missing", "Anchoring snapshot was not created.")
    if inserted is not None:
        await repo.set_parcel_ledger_status(session, parcel_id, "PENDING")
        await audit.record(
            session,
            principal,
            "ANCHOR_SNAPSHOT_CREATED",
            "SUCCESS",
            "REGISTRATION_ANCHOR",
            anchor.id,
            anchor.registration_application_id,
            {
                "parcelId": str(parcel_id),
                "anchorKey": anchor.anchor_key,
                "payloadSha256": anchor.payload_sha256,
                "schema": ANCHOR_SCHEMA,
            },
        )
    return anchor, inserted is not None


def _payload_field(canonical_payload: str, field: str) -> str:
    import json

    return str(json.loads(canonical_payload)[field])


@dataclass(frozen=True, slots=True)
class AnchorRequestResult:
    anchor: repo.AnchorRow
    created: bool
    reset_from: str | None
    replayed: bool


async def request_anchor(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    parcel_id: UUID,
) -> AnchorRequestResult:
    """Officer/admin request: create the snapshot, or re-queue a failed anchor.

    Idempotent: a PENDING, SUBMITTED or ANCHORED anchor is returned unchanged.
    """
    async with session.begin():
        parcel = await repo.registered_parcel(session, parcel_id)
        if parcel is None:
            raise AnchoringError("parcel_not_found", "No such parcel.", http_status=404)
        if parcel.status != "REGISTERED" or parcel.registered_at is None:
            raise AnchoringError(
                "parcel_not_registered",
                "Only a REGISTERED parcel can be anchored.",
            )
        anchor, created = await ensure_snapshot(session, settings, principal, parcel_id)
        reset_from: str | None = None
        if not created and anchor.status in ("FAILED_RETRYABLE", "FAILED_PERMANENT"):
            locked = await repo.find_anchor_for_parcel(session, parcel_id, for_update=True)
            if locked is not None and locked.status in ("FAILED_RETRYABLE", "FAILED_PERMANENT"):
                reset_from = locked.status
                await repo.update_anchor(
                    session,
                    locked.id,
                    None,
                    status="PENDING",
                    next_attempt_at=_now(),
                    locked_until=None,
                    locked_by=None,
                )
                await repo.set_parcel_ledger_status(session, parcel_id, "PENDING")
                await audit.record(
                    session,
                    principal,
                    "ANCHOR_RETRY_REQUESTED",
                    "SUCCESS",
                    "REGISTRATION_ANCHOR",
                    locked.id,
                    locked.registration_application_id,
                    {
                        "parcelId": str(parcel_id),
                        "fromStatus": reset_from,
                        "lastErrorClass": locked.last_error_class,
                        "attemptCount": locked.attempt_count,
                    },
                )
        elif not created:
            await audit.record(
                session,
                principal,
                "ANCHOR_REQUESTED",
                "REPLAYED",
                "REGISTRATION_ANCHOR",
                anchor.id,
                anchor.registration_application_id,
                {"parcelId": str(parcel_id), "status": anchor.status},
            )
    async with session.begin():
        final = await repo.find_anchor_for_parcel(session, parcel_id)
    assert final is not None
    return AnchorRequestResult(
        anchor=final,
        created=created,
        reset_from=reset_from,
        replayed=not created and not reset_from,
    )


# ---------------------------------------------------------------------------
# Processing (worker, or an inline officer request)
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class ProcessOutcome:
    anchor_id: UUID
    status: str
    detail: str


async def _mark_anchored(
    session: AsyncSession,
    gateway: BlockchainGateway,
    anchor: repo.AnchorRow,
    worker_id: str,
    ledger: LedgerAnchor,
    block_number: int | None,
    via: str,
) -> None:
    if block_number is None:
        try:
            block_number = (await gateway.lookup_transaction(ledger.tx_id)).block_number
        except GatewayError as exc:
            # Recorded as unknown, never guessed. A later read can fill it in.
            logger.warning("anchor_block_lookup_failed", classification=exc.classification)
    async with session.begin():
        if not await repo.update_anchor(
            session,
            anchor.id,
            worker_id,
            status="ANCHORED",
            fabric_tx_id=ledger.tx_id,
            block_number=block_number,
            ledger_tx_timestamp=ledger.tx_timestamp,
            confirmed_at=_now(),
            locked_until=None,
            locked_by=None,
            last_error_class=None,
            last_error_detail=None,
        ):
            # Lease lost: another worker owns the anchor and will reconcile it.
            logger.warning("anchor_lease_lost", anchor_id=str(anchor.id), worker_id=worker_id)
            return
        await repo.set_parcel_ledger_status(session, anchor.parcel_id, "ANCHORED")
        await audit.record(
            session,
            SYSTEM_WORKER if worker_id.startswith("worker:") else _actor_for(worker_id),
            "ANCHOR_CONFIRMED",
            "SUCCESS",
            "REGISTRATION_ANCHOR",
            anchor.id,
            anchor.registration_application_id,
            {
                "parcelId": str(anchor.parcel_id),
                "anchorKey": anchor.anchor_key,
                "fabricTxId": ledger.tx_id,
                "blockNumber": block_number,
                "via": via,
                "channel": anchor.channel_name,
                "chaincode": anchor.chaincode_name,
            },
        )


def _actor_for(worker_id: str) -> Principal:
    """Inline processing is attributed to the requesting user (worker id 'user:<sub>')."""
    subject = worker_id.removeprefix("user:")
    return Principal(
        subject=subject,
        username=subject,
        email=None,
        roles=frozenset(),
        client_id="sl-dlrbvp-api",
    )


async def _fail(
    session: AsyncSession,
    settings: Settings,
    anchor: repo.AnchorRow,
    worker_id: str,
    attempt_no: int,
    error: GatewayError,
    *,
    permanent_class: str | None = None,
) -> str:
    exhausted = attempt_no >= settings.anchor_max_attempts
    if permanent_class is not None or not error.retryable or exhausted:
        new_status = "FAILED_PERMANENT"
        error_class = permanent_class or (
            "RETRY_EXHAUSTED" if error.retryable and exhausted else error.classification
        )
        next_at = _now()
    else:
        new_status = "FAILED_RETRYABLE"
        error_class = error.classification
        next_at = _now() + timedelta(seconds=backoff_seconds(settings, attempt_no))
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
            logger.warning("anchor_lease_lost", anchor_id=str(anchor.id), worker_id=worker_id)
            return anchor.status
        await repo.set_parcel_ledger_status(session, anchor.parcel_id, new_status)
        await audit.record(
            session,
            SYSTEM_WORKER if worker_id.startswith("worker:") else _actor_for(worker_id),
            "ANCHOR_ATTEMPT_FAILED",
            "FAILED",
            "REGISTRATION_ANCHOR",
            anchor.id,
            anchor.registration_application_id,
            {
                "parcelId": str(anchor.parcel_id),
                "attempt": attempt_no,
                "errorClass": error_class,
                "submitted": error.submitted,
                "toStatus": new_status,
                "nextAttemptAt": next_at.isoformat() if new_status == "FAILED_RETRYABLE" else None,
            },
        )
    logger.warning(
        "anchor_attempt_failed",
        anchor_id=str(anchor.id),
        attempt=attempt_no,
        classification=error.classification,
        submitted=error.submitted,
        to_status=new_status,
    )
    return new_status


async def process_claimed(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    anchor: repo.AnchorRow,
    worker_id: str,
) -> ProcessOutcome:
    """Run one attempt for an anchor this worker has leased.

    Never holds a database transaction across a ledger call.
    """
    attempt_no = anchor.attempt_count + 1
    correlation = correlation_id_var.get()
    expected = anchor.ledger_input_dict

    # Integrity of our own snapshot before anything leaves the database.
    if sha256_hex(anchor.canonical_payload) != anchor.payload_sha256 or (
        expected.get("payloadHash") != anchor.payload_sha256
    ):
        error = GatewayError(
            "SNAPSHOT_INVALID", retryable=False, submitted="NO", detail="snapshot hash mismatch"
        )
        status_ = await _fail(session, settings, anchor, worker_id, attempt_no, error)
        return ProcessOutcome(anchor.id, status_, "snapshot invalid")

    async with session.begin():
        abandoned = await repo.abandon_open_attempts(session, anchor.id)
        await repo.update_anchor(session, anchor.id, worker_id, attempt_count=attempt_no)
        reconcile_id = await repo.insert_attempt(
            session,
            anchor=anchor,
            attempt_no=attempt_no,
            operation="RECONCILE",
            function=FUNCTION_RECONCILE,
            worker_id=worker_id,
            correlation_id=correlation,
        )
    if abandoned:
        logger.info("anchor_abandoned_attempts_closed", anchor_id=str(anchor.id), count=abandoned)

    # 1. Reconcile: the ledger is asked first, every time.
    try:
        found = await gateway.get_anchor(anchor.anchor_key)
    except GatewayError as exc:
        async with session.begin():
            await repo.finish_attempt(
                session,
                reconcile_id,
                outcome="FAILED",
                error_class=exc.classification,
                error_submitted=exc.submitted,
                error_detail=exc.detail,
            )
        status_ = await _fail(session, settings, anchor, worker_id, attempt_no, exc)
        return ProcessOutcome(anchor.id, status_, f"reconcile failed: {exc.classification}")

    if found is not None:
        if found.ledger_input() == expected:
            async with session.begin():
                await repo.finish_attempt(
                    session, reconcile_id, outcome="FOUND_ON_LEDGER", fabric_tx_id=found.tx_id
                )
            await _mark_anchored(session, gateway, anchor, worker_id, found, None, "reconcile")
            return ProcessOutcome(anchor.id, "ANCHORED", "found on ledger")
        conflict = GatewayError(
            "ANCHOR_CONFLICT",
            retryable=False,
            submitted="NO",
            detail="the ledger holds different content under this anchor key",
        )
        async with session.begin():
            await repo.finish_attempt(
                session,
                reconcile_id,
                outcome="CONFLICT",
                fabric_tx_id=found.tx_id,
                error_class="ANCHOR_CONFLICT",
                error_submitted="NO",
                error_detail=conflict.detail,
            )
        status_ = await _fail(session, settings, anchor, worker_id, attempt_no, conflict)
        return ProcessOutcome(anchor.id, status_, "ledger conflict")

    # 2. Not on the ledger: record the intent durably, then submit.
    async with session.begin():
        await repo.finish_attempt(session, reconcile_id, outcome="NOT_ON_LEDGER")
        still_ours = await repo.update_anchor(
            session,
            anchor.id,
            worker_id,
            status="SUBMITTED",
            submitted_at=_now(),
            locked_until=_now() + timedelta(seconds=settings.anchor_lease_seconds),
        )
        if not still_ours:
            return ProcessOutcome(anchor.id, anchor.status, "lease lost before submit")
        await repo.set_parcel_ledger_status(session, anchor.parcel_id, "SUBMITTED")
        submit_id = await repo.insert_attempt(
            session,
            anchor=anchor,
            attempt_no=attempt_no,
            operation="SUBMIT",
            function=FUNCTION_SUBMIT,
            worker_id=worker_id,
            correlation_id=correlation,
        )

    try:
        result = await gateway.submit_anchor(canonical_json(expected))
    except GatewayError as exc:
        async with session.begin():
            await repo.finish_attempt(
                session,
                submit_id,
                outcome="FAILED",
                fabric_tx_id=exc.transaction_id,
                error_class=exc.classification,
                error_submitted=exc.submitted,
                error_detail=exc.detail,
            )
        status_ = await _fail(session, settings, anchor, worker_id, attempt_no, exc)
        return ProcessOutcome(anchor.id, status_, f"submit failed: {exc.classification}")

    if result.anchor.ledger_input() != expected:  # pragma: no cover - chaincode refuses this
        conflict = GatewayError(
            "ANCHOR_CONFLICT",
            retryable=False,
            submitted="YES",
            detail="ledger returned other content",
        )
        async with session.begin():
            await repo.finish_attempt(
                session,
                submit_id,
                outcome="CONFLICT",
                fabric_tx_id=result.transaction_id,
                error_class="ANCHOR_CONFLICT",
                error_submitted="YES",
                error_detail=conflict.detail,
            )
        status_ = await _fail(session, settings, anchor, worker_id, attempt_no, conflict)
        return ProcessOutcome(anchor.id, status_, "ledger conflict")

    async with session.begin():
        await repo.finish_attempt(
            session,
            submit_id,
            outcome="COMMITTED" if result.outcome == "ANCHORED" else "ALREADY_ANCHORED",
            fabric_tx_id=result.transaction_id,
            block_number=result.block_number,
            validation_code=result.validation_code,
        )
    # For ALREADY_ANCHORED the committing transaction is the ORIGINAL one in the record.
    block = result.block_number if result.anchor.tx_id == result.transaction_id else None
    await _mark_anchored(session, gateway, anchor, worker_id, result.anchor, block, "submit")
    return ProcessOutcome(anchor.id, "ANCHORED", result.outcome)


async def process_parcel_now(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    principal: Principal,
    parcel_id: UUID,
) -> ProcessOutcome | None:
    """Attempt anchoring inline for an officer request, if no worker holds it."""
    async with session.begin():
        current = await repo.find_anchor_for_parcel(session, parcel_id)
        if current is None or current.status == "ANCHORED":
            return None
        claimed = await repo.claim(
            session,
            worker_id=f"user:{principal.subject}",
            lease_seconds=settings.anchor_lease_seconds,
            anchor_id=current.id,
        )
    if claimed is None:
        return None
    return await process_claimed(session, settings, gateway, claimed, f"user:{principal.subject}")


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class VerificationReport:
    result: VerificationResult
    parcel_id: UUID
    parcel_ref: str
    ledger_status: str
    anchor_key: str | None
    expected_payload_sha256: str | None
    recomputed_payload_sha256: str | None
    ledger_payload_sha256: str | None
    fabric_tx_id: str | None
    block_number: int | None
    checks: dict[str, bool | None]
    detail: str
    verified_at: datetime


async def verify_parcel(
    session: AsyncSession,
    settings: Settings,
    gateway: BlockchainGateway,
    principal: Principal,
    parcel_id: UUID,
    *,
    record_audit: bool = True,
) -> VerificationReport:
    """Recompute the commitment from live PostgreSQL state and compare with the ledger.

    Read-only towards both stores: a MISMATCH is reported and audited, never
    "repaired" in either direction. ``record_audit=False`` is used when the
    check is one step of a larger audited operation (M8 certificate issuance
    and certificate verification), so it is not recorded twice.
    """
    async with session.begin():
        parcel = await repo.registered_parcel(session, parcel_id)
        if parcel is None:
            raise AnchoringError("parcel_not_found", "No such parcel.", http_status=404)
        anchor = await repo.find_anchor_for_parcel(session, parcel_id)
        try:
            live = await build_documents(session, parcel_id)
        except CanonicalizationError:
            live = None

    checks: dict[str, bool | None] = {
        "snapshotSelfConsistent": None,
        "liveMatchesSnapshot": None,
        "ledgerMatchesSnapshot": None,
        "geometryHashMatches": None,
        "ownershipHashMatches": None,
    }
    ledger: LedgerAnchor | None = None
    result: VerificationResult
    detail: str

    if anchor is None or anchor.status != "ANCHORED":
        result = "NOT_ANCHORED"
        detail = "No confirmed ledger anchor exists for this parcel yet."
    else:
        checks["snapshotSelfConsistent"] = (
            sha256_hex(anchor.canonical_payload) == anchor.payload_sha256
            and sha256_hex(anchor.ownership_state_canonical) == anchor.ownership_state_sha256
        )
        if live is not None:
            checks["liveMatchesSnapshot"] = live.payload_sha256 == anchor.payload_sha256
            checks["geometryHashMatches"] = live.geometry_sha256 == anchor.geometry_sha256
            checks["ownershipHashMatches"] = (
                live.ownership_state_sha256 == anchor.ownership_state_sha256
            )
        else:
            checks["liveMatchesSnapshot"] = False
        try:
            ledger = await gateway.get_anchor(anchor.anchor_key)
        except GatewayError as exc:
            result = "LEDGER_UNAVAILABLE"
            detail = f"The ledger could not be read ({exc.classification}). Nothing was changed."
        else:
            if ledger is None:
                result = "ANCHOR_NOT_FOUND"
                detail = "The database records an anchor, but the ledger has no such anchor."
            else:
                checks["ledgerMatchesSnapshot"] = (
                    ledger.ledger_input() == anchor.ledger_input_dict
                    and ledger.tx_id == anchor.fabric_tx_id
                )
                if all(v is True for v in checks.values()):
                    result = "MATCH"
                    detail = "Live registration, anchoring snapshot and ledger anchor agree."
                else:
                    result = "MISMATCH"
                    failed = sorted(k for k, v in checks.items() if v is not True)
                    detail = "Integrity check failed: " + ", ".join(failed) + "."

    report = VerificationReport(
        result=result,
        parcel_id=parcel_id,
        parcel_ref=parcel.parcel_ref,
        ledger_status=parcel.ledger_status,
        anchor_key=anchor.anchor_key if anchor else None,
        expected_payload_sha256=anchor.payload_sha256 if anchor else None,
        recomputed_payload_sha256=live.payload_sha256 if live else None,
        ledger_payload_sha256=ledger.payload_hash if ledger else None,
        fabric_tx_id=anchor.fabric_tx_id if anchor else None,
        block_number=anchor.block_number if anchor else None,
        checks=checks,
        detail=detail,
        verified_at=_now(),
    )
    if not record_audit:
        if result == "MISMATCH":
            logger.warning("ledger_verification_mismatch", parcel_id=str(parcel_id))
        return report
    async with session.begin():
        await audit.record(
            session,
            principal,
            "LEDGER_VERIFICATION_PERFORMED",
            "SUCCESS" if result in ("MATCH", "NOT_ANCHORED") else "FAILED",
            "REGISTRATION_ANCHOR" if anchor else "PARCEL",
            anchor.id if anchor else parcel_id,
            parcel.registration_application_id,
            {
                "parcelId": str(parcel_id),
                "result": result,
                "failedChecks": sorted(k for k, v in checks.items() if v is False),
            },
        )
    if result == "MISMATCH":
        logger.warning("ledger_verification_mismatch", parcel_id=str(parcel_id))
    return report


def citizen_ledger_label(ledger_status: str) -> str:
    """Plain-language status for citizens; no ledger jargon or diagnostics."""
    return {
        "NOT_ANCHORED": "Integrity record not yet created",
        "PENDING": "Integrity record in progress",
        "SUBMITTED": "Integrity record in progress",
        "FAILED_RETRYABLE": "Integrity record in progress",
        "FAILED_PERMANENT": "Integrity record delayed - the registry office is following up",
        "ANCHORED": "Integrity record created",
    }.get(ledger_status, "Integrity record status unavailable")
