"""PR1-M7 ledger anchoring contracts.

Authenticated officer/admin responses only. Diagnostics (error classes, worker
ids, attempt logs) appear in the national-administrator views; officers see the
status, the transaction reference and a verification result in plain terms.
Citizens never receive these models: they get `ledgerStatusLabel` only.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

LedgerStatus = Literal[
    "NOT_ANCHORED", "PENDING", "SUBMITTED", "ANCHORED", "FAILED_RETRYABLE", "FAILED_PERMANENT"
]
VerificationResult = Literal[
    "MATCH", "MISMATCH", "NOT_ANCHORED", "LEDGER_UNAVAILABLE", "ANCHOR_NOT_FOUND"
]

LEDGER_NOTICE = (
    "PROTOTYPE — the ledger anchor is integrity evidence for a synthetic prototype record on a "
    "development Hyperledger Fabric network. It is not a legally binding Sierra Leone land "
    "title and does not register land. PostgreSQL remains the system of record."
)


class _Request(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class _Response(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class AnchorRequest(_Request):
    process_now: bool = Field(
        default=False,
        alias="processNow",
        description="Attempt the ledger submission inside this request if no worker holds it.",
    )


class LedgerAnchorSummary(_Response):
    anchor_key: str = Field(alias="anchorKey")
    anchor_schema: str = Field(alias="anchorSchema")
    payload_sha256: str = Field(alias="payloadSha256")
    geometry_sha256: str = Field(alias="geometrySha256")
    ownership_state_sha256: str = Field(alias="ownershipStateSha256")
    channel: str
    chaincode: str
    fabric_tx_id: str | None = Field(default=None, alias="fabricTxId")
    block_number: int | None = Field(default=None, alias="blockNumber")
    submitted_at: datetime | None = Field(default=None, alias="submittedAt")
    confirmed_at: datetime | None = Field(default=None, alias="confirmedAt")
    attempt_count: int = Field(alias="attemptCount")
    next_attempt_at: datetime | None = Field(default=None, alias="nextAttemptAt")
    last_error_class: str | None = Field(default=None, alias="lastErrorClass")


class ParcelLedgerResponse(_Response):
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    parcel_status: str = Field(alias="parcelStatus")
    ledger_status: LedgerStatus = Field(alias="ledgerStatus")
    ledger_status_label: str = Field(alias="ledgerStatusLabel")
    anchor: LedgerAnchorSummary | None = None
    allowed_actions: list[str] = Field(alias="allowedActions")
    notice: str = LEDGER_NOTICE


class AnchorRequestResponse(_Response):
    ledger: ParcelLedgerResponse
    created: bool
    replayed: bool
    reset_from: str | None = Field(default=None, alias="resetFrom")
    processed: bool
    process_detail: str | None = Field(default=None, alias="processDetail")


class VerificationResponse(_Response):
    result: VerificationResult
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    ledger_status: LedgerStatus = Field(alias="ledgerStatus")
    anchor_key: str | None = Field(default=None, alias="anchorKey")
    expected_payload_sha256: str | None = Field(default=None, alias="expectedPayloadSha256")
    recomputed_payload_sha256: str | None = Field(default=None, alias="recomputedPayloadSha256")
    ledger_payload_sha256: str | None = Field(default=None, alias="ledgerPayloadSha256")
    fabric_tx_id: str | None = Field(default=None, alias="fabricTxId")
    block_number: int | None = Field(default=None, alias="blockNumber")
    checks: dict[str, bool | None]
    detail: str
    verified_at: datetime = Field(alias="verifiedAt")
    notice: str = LEDGER_NOTICE


class AttemptResponse(_Response):
    attempt_no: int = Field(alias="attemptNo")
    operation: str
    worker_id: str = Field(alias="workerId")
    started_at: datetime = Field(alias="startedAt")
    finished_at: datetime | None = Field(default=None, alias="finishedAt")
    outcome: str | None = None
    fabric_tx_id: str | None = Field(default=None, alias="fabricTxId")
    block_number: int | None = Field(default=None, alias="blockNumber")
    validation_code: str | None = Field(default=None, alias="validationCode")
    error_class: str | None = Field(default=None, alias="errorClass")
    error_submitted: str | None = Field(default=None, alias="errorSubmitted")
    error_detail: str | None = Field(default=None, alias="errorDetail")


class AnchorDetailResponse(_Response):
    """National-administrator diagnostics. No personal data: hashes and refs only."""

    id: UUID
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    registration_decision_id: UUID = Field(alias="registrationDecisionId")
    status: LedgerStatus
    anchor: LedgerAnchorSummary
    ledger_input: dict[str, str] = Field(alias="ledgerInput")
    ledger_tx_timestamp: str | None = Field(default=None, alias="ledgerTxTimestamp")
    last_error_detail: str | None = Field(default=None, alias="lastErrorDetail")
    last_error_at: datetime | None = Field(default=None, alias="lastErrorAt")
    locked_by: str | None = Field(default=None, alias="lockedBy")
    locked_until: datetime | None = Field(default=None, alias="lockedUntil")
    requested_by_subject: str = Field(alias="requestedBySubject")
    created_at: datetime = Field(alias="createdAt")
    attempts: list[AttemptResponse]
    notice: str = LEDGER_NOTICE


class LedgerHealthResponse(_Response):
    enabled: bool
    reachable: bool
    detail: str
    channel: str
    chaincode: str
    contract_version: str | None = Field(default=None, alias="contractVersion")


class AnchorListItem(_Response):
    id: UUID
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    status: LedgerStatus
    attempt_count: int = Field(alias="attemptCount")
    fabric_tx_id: str | None = Field(default=None, alias="fabricTxId")
    last_error_class: str | None = Field(default=None, alias="lastErrorClass")
    updated_at: datetime = Field(alias="updatedAt")


class BlockchainStatusResponse(_Response):
    ledger: LedgerHealthResponse
    counts: dict[str, int]
    recent: list[AnchorListItem]
    notice: str = LEDGER_NOTICE
