"""PR1-M9 ownership transfer contracts.

Two deliberately separate families (as in M8, ADR-0010):

* citizen models - the caller's own holdings and transfers in plain language:
  no ledger transaction ids, no hashes, no officer notes, and the other party
  only as a masked name or not at all;
* officer/administrator models - parcel context, full ownership chronology,
  decisions, integrity and ledger diagnostics.

Request models forbid unknown fields: a client cannot supply an owner, a
share, a status, a ledger result or a certificate. There is no public transfer
or ownership-history model at all.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.schemas.certificates import CertificateSummary

TransferStatus = Literal["SUBMITTED", "UNDER_REVIEW", "APPROVED", "REJECTED", "CANCELLED"]
LedgerState = Literal[
    "NOT_ANCHORED", "PENDING", "SUBMITTED", "ANCHORED", "FAILED_RETRYABLE", "FAILED_PERMANENT"
]
TransferVerification = Literal[
    "MATCH", "MISMATCH", "NOT_ANCHORED", "ANCHOR_NOT_FOUND", "LEDGER_UNAVAILABLE"
]

TRANSFER_NOTICE = (
    "PROTOTYPE — a transfer here is a prototype workflow record on synthetic data. It is NOT a "
    "legally binding Sierra Leone conveyance and does not transfer land. LEGAL VALIDATION "
    "REQUIRED for every real transfer formality (instruments, signatures, consents, taxes, "
    "stamp duty and approvals)."
)

RECIPIENT_NOTICE = (
    "Share this prototype recipient code only with a person who intends to transfer a "
    "prototype parcel to you. It is not an identity number and reveals no contact details."
)


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class _Request(_Model):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


# ---------------------------------------------------------------------------
# Citizen requests / responses
# ---------------------------------------------------------------------------
class RecipientCodeResponse(_Model):
    recipient_code: str
    notice: str = RECIPIENT_NOTICE


class ResolveRecipientRequest(_Request):
    recipient_code: str = Field(min_length=1, max_length=32)


class RecipientPreviewResponse(_Model):
    recipient_code: str
    masked_name: str | None
    notice: str = (
        "Check that this masked name is the person you intend. The prototype shows no other "
        "details about them."
    )


class CreateTransferRequest(_Request):
    parcel_id: UUID
    recipient_code: str = Field(min_length=1, max_length=32)
    expected_ownership_state_ref: str = Field(min_length=1, max_length=64)
    notes: str | None = Field(default=None, max_length=1000)


class CancelTransferRequest(_Request):
    expected_version: int = Field(ge=1)


class ActiveTransferSummary(_Model):
    id: UUID
    transfer_ref: str
    status: TransferStatus
    status_label: str


class Holding(_Model):
    parcel_id: UUID
    parcel_ref: str
    district: str
    community: str | None
    area_sqm: Decimal
    interest_type: str
    share: str
    owned_since: date
    ownership_source: str
    ownership_state_ref: str | None
    integrity_record_label: str
    can_request_transfer: bool
    transfer_problems: list[str]
    active_transfer: ActiveTransferSummary | None
    notice: str = TRANSFER_NOTICE


class HoldingList(_Model):
    items: list[Holding]


class CitizenTransfer(_Model):
    id: UUID
    transfer_ref: str
    parcel_ref: str
    direction: Literal["OUTGOING", "INCOMING"]
    status: TransferStatus
    status_label: str
    version: int
    counterpart_masked_name: str | None
    requested_at: datetime
    effective_date: date | None
    rejection_reason: str | None
    integrity_record_label: str
    replacement_certificate_label: str | None
    can_cancel: bool
    notice: str = TRANSFER_NOTICE


class CitizenTransferList(_Model):
    items: list[CitizenTransfer]


# ---------------------------------------------------------------------------
# Officer / administrator
# ---------------------------------------------------------------------------
class StartTransferReviewRequest(_Request):
    expected_version: int = Field(ge=1)


class ApproveTransferRequest(_Request):
    expected_version: int = Field(ge=1)
    approval_note: str | None = Field(default=None, max_length=2000)
    internal_note: str | None = Field(default=None, max_length=2000)
    process_now: bool = Field(
        default=False,
        description="After the database commit, attempt the ledger anchor and the replacement "
        "certificate inside this request if no worker holds them.",
    )


class RejectTransferRequest(_Request):
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=2000)
    internal_note: str | None = Field(default=None, max_length=2000)


class RetryTransferAnchorRequest(_Request):
    process_now: bool = False


class ReplacementCertificateRequest(_Request):
    process_now: bool = False


class TransferQueueItem(_Model):
    id: UUID
    transfer_ref: str
    parcel_id: UUID
    parcel_ref: str
    status: TransferStatus
    version: int
    requested_at: datetime
    transferor_name: str
    transferee_name: str
    effective_date: date | None
    ledger_status: LedgerState


class TransferQueueResponse(_Model):
    items: list[TransferQueueItem]
    total: int
    page: int
    page_size: int
    notice: str = TRANSFER_NOTICE


class InterestHistoryItem(_Model):
    id: UUID
    party_type: str
    party_name: str
    interest_type: str
    share: str
    start_date: date
    end_date: date | None
    is_current: bool
    source_event: str
    transfer_ref: str | None
    closed_by_transfer_ref: str | None
    end_reason: str | None


class TransferAnchorResponse(_Model):
    anchor_key: str
    anchor_schema: str
    status: LedgerState
    payload_sha256: str
    ownership_state_sha256: str
    channel: str
    chaincode: str
    chaincode_function: str
    fabric_tx_id: str | None
    block_number: int | None
    ledger_tx_timestamp: str | None
    submitted_at: datetime | None
    confirmed_at: datetime | None
    attempt_count: int
    next_attempt_at: datetime | None
    last_error_class: str | None
    ledger_input: dict[str, str]


class TransferAttemptResponse(_Model):
    attempt_no: int
    operation: str
    worker_id: str
    started_at: datetime
    finished_at: datetime | None
    outcome: str | None
    fabric_tx_id: str | None
    block_number: int | None
    error_class: str | None
    error_submitted: str | None


class TransferDecisionResponse(_Model):
    decision: Literal["APPROVED", "REJECTED"]
    reason: str | None
    internal_note: str | None
    registration_check: str | None
    previous_transfer_check: str | None
    decided_by_subject: str
    decided_at: datetime


class TransferEventResponse(_Model):
    event_type: str
    from_status: str | None
    to_status: str | None
    occurred_at: datetime
    actor_subject: str
    details: dict[str, Any]


class TransferDetail(_Model):
    id: UUID
    transfer_ref: str
    status: TransferStatus
    version: int
    parcel_id: UUID
    parcel_ref: str
    district: str
    community: str | None
    area_sqm: Decimal
    registration_ledger_status: LedgerState
    transferor_name: str
    transferee_name: str
    transferee_recipient_code: str
    interest_type: str
    share: str
    notes: str | None
    requested_by_subject: str
    requested_at: datetime
    expected_ownership_state_ref: str
    new_ownership_state_ref: str
    current_ownership_state_ref: str | None
    request_sha256: str
    request: dict[str, Any]
    review_started_at: datetime | None
    review_started_by_subject: str | None
    approved_at: datetime | None
    effective_date: date | None
    cancelled_at: datetime | None
    current_ownership: list[InterestHistoryItem]
    ownership_history: list[InterestHistoryItem]
    decision: TransferDecisionResponse | None
    ledger_status: LedgerState
    anchor: TransferAnchorResponse | None
    attempts: list[TransferAttemptResponse]
    events: list[TransferEventResponse]
    previous_certificate: CertificateSummary | None
    current_certificate: CertificateSummary | None
    replacement_certificates: list[CertificateSummary]
    warnings: list[str]
    allowed_actions: list[str]
    notice: str = TRANSFER_NOTICE


class TransferDecisionResultResponse(_Model):
    transfer: TransferDetail
    replayed: bool
    process_detail: str | None


class TransferVerificationResponse(_Model):
    result: TransferVerification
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


class ReplacementCertificateResponse(_Model):
    status: str
    certificate: CertificateSummary | None


class ParcelTransfersResponse(_Model):
    parcel_id: UUID
    parcel_ref: str
    current_ownership_state_ref: str | None
    transfers: list[TransferQueueItem]
    ownership_history: list[InterestHistoryItem]
    notice: str = TRANSFER_NOTICE
