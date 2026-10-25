"""PR1-M8 certificate contracts.

Three deliberately separate families (ADR-0010: public and authenticated
paths use different schemas, never one schema with conditional fields):

* officer/administrator models - lifecycle, ledger commitments, diagnostics;
* citizen models - the owner's own certificates, no ledger diagnostics;
* public models - the minimised projection, masked owner name, no ids.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

CertificateStatus = Literal[
    "PREPARING", "PENDING_ANCHOR", "ISSUED", "REVOKED", "SUPERSEDED", "FAILED"
]
CommitmentStatus = Literal[
    "PENDING", "SUBMITTED", "ANCHORED", "FAILED_RETRYABLE", "FAILED_PERMANENT"
]
InternalVerification = Literal[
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
RevocationReasonCode = Literal[
    "ISSUED_IN_ERROR", "DATA_CORRECTION_REQUIRED", "FRAUD_SUSPECTED", "SYNTHETIC_TEST"
]

CERTIFICATE_NOTICE = (
    "PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE. A prototype certificate generated from "
    "synthetic data by the SL-DLRBVP Prototype Registry Authority (a fictional authority). "
    "LEGAL VALIDATION REQUIRED."
)


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class _Request(_Model):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------
class IssueCertificateRequest(_Request):
    process_now: bool = Field(
        default=False,
        description="Attempt the ledger submission inside this request if no worker holds it.",
    )


class RevokeCertificateRequest(_Request):
    reason_code: RevocationReasonCode
    reason: str = Field(min_length=1, max_length=2000)
    process_now: bool = False


class RetryCommitmentRequest(_Request):
    kind: Literal["ISSUE", "REVOKE"]
    process_now: bool = False


# ---------------------------------------------------------------------------
# Officer / administrator
# ---------------------------------------------------------------------------
class CommitmentResponse(_Model):
    kind: Literal["ISSUE", "REVOKE"]
    ledger_key: str
    status: CommitmentStatus
    chaincode_function: str
    channel: str
    chaincode: str
    fabric_tx_id: str | None
    block_number: int | None
    ledger_tx_timestamp: str | None
    submitted_at: datetime | None
    confirmed_at: datetime | None
    attempt_count: int
    next_attempt_at: datetime | None
    last_error_class: str | None
    ledger_input: dict[str, str]


class AttemptResponse(_Model):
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


class HistoryEventResponse(_Model):
    event_type: str
    occurred_at: datetime
    actor_subject: str
    details: dict[str, Any]


class CertificateSummary(_Model):
    id: UUID
    certificate_number: str
    status: CertificateStatus
    parcel_id: UUID
    parcel_ref: str
    template_version: str
    generated_at: datetime
    issued_at: datetime | None
    revoked_at: datetime | None
    pdf_sha256: str | None
    issue_tx_id: str | None


class CertificateDetail(CertificateSummary):
    public_verification_id: str
    verification_url: str
    certificate_schema: str
    snapshot_schema: str
    issuance_context: str
    snapshot_sha256: str
    snapshot: dict[str, Any]
    pdf_size_bytes: int | None
    revocation_reason_code: str | None
    revocation_reason: str | None
    revoked_by_subject: str | None
    superseded_at: datetime | None
    #: PR1-M9 supersession chain (officer view).
    superseded_by_certificate_id: UUID | None = None
    supersedes_certificate_id: UUID | None = None
    transfer_id: UUID | None = None
    failed_at: datetime | None
    failure_class: str | None
    requested_by_subject: str
    qr_svg_data_uri: str
    commitments: list[CommitmentResponse]
    attempts: list[AttemptResponse]
    history: list[HistoryEventResponse]
    allowed_actions: list[str]
    notice: str = CERTIFICATE_NOTICE


class EligibilityResponse(_Model):
    eligible: bool
    problems: list[str]
    registration_ledger_status: str
    registration_verification: str | None


class ParcelCertificatesResponse(_Model):
    parcel_id: UUID
    parcel_ref: str
    eligibility: EligibilityResponse
    current: CertificateSummary | None
    certificates: list[CertificateSummary]
    allowed_actions: list[str]
    notice: str = CERTIFICATE_NOTICE


class IssueCertificateResponse(_Model):
    certificate: CertificateDetail
    created: bool
    replayed: bool
    processed: bool
    process_detail: str | None


class RevokeCertificateResponse(_Model):
    certificate: CertificateDetail
    replayed: bool
    process_detail: str | None


class CertificateVerificationResponse(_Model):
    result: InternalVerification
    public_status: PublicStatus
    certificate_id: UUID
    certificate_number: str
    certificate_status: CertificateStatus
    checks: dict[str, bool | None]
    registration_verification: str | None
    expected_pdf_sha256: str | None
    ledger_pdf_sha256: str | None
    issue_tx_id: str | None
    detail: str
    verified_at: datetime


class CertificateCountsResponse(_Model):
    counts: dict[str, int]


# ---------------------------------------------------------------------------
# Citizen (owner of record)
# ---------------------------------------------------------------------------
class CitizenCertificate(_Model):
    id: UUID
    certificate_number: str
    parcel_ref: str
    status: CertificateStatus
    status_label: str
    certificate_date: date
    issued_at: datetime | None
    revoked_at: datetime | None
    verification_url: str
    integrity_record_label: str
    notice: str = CERTIFICATE_NOTICE


class CitizenCertificateList(_Model):
    items: list[CitizenCertificate]


class DownloadLinkResponse(_Model):
    #: Relative API path; the client prefixes its own API base URL.
    path: str
    expires_in_seconds: int


# ---------------------------------------------------------------------------
# Public (no login). Minimised projection only.
# ---------------------------------------------------------------------------
class PublicVerificationResponse(_Model):
    result: PublicStatus
    checked_at: datetime
    certificate_number: str | None = None
    parcel_ref: str | None = None
    owner_name: str | None = Field(default=None, description="Masked per ADR-0010.")
    district: str | None = None
    community: str | None = None
    area_sqm: Decimal | None = None
    registration_date: date | None = None
    certificate_date: date | None = None
    valid_from: date | None = None
    revoked_on: date | None = None
    superseded_by: str | None = None
    issuing_authority: str | None = None
    integrity: Literal["MATCH", "UNAVAILABLE"] | None = None
    message: str
    disclaimer: str


class PublicPdfCheckResponse(_Model):
    result: Literal["MATCH", "MISMATCH", "INVALID", "UNAVAILABLE"]
    certificate_status: str
    certificate_number: str | None
    checked_at: datetime
    message: str
    disclaimer: str
