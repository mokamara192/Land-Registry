"""Canonical certificate documents (PR1-M8).

Specification: ``docs/prototype/CERTIFICATE-SPECIFICATION.md``. Same canonical
JSON rules as the M7 registration anchor (``app.blockchain.canonical``):
sorted keys, compact separators, strings/null/arrays/objects only, NFC, UTC
microsecond timestamps.

Three documents, each versioned by its schema string:

* the **snapshot** (``sl-dlrbvp/certificate-snapshot/v1``): every value printed
  on the certificate, frozen at issuance. It may contain the owner display name
  because the certificate face shows it (ADR-0007); it never contains contact
  details, identity numbers, documents, geometry or storage keys. It stays in
  PostgreSQL and is never sent to the ledger.
* the **issue commitment** (``sl-dlrbvp/certificate-anchor/v1``,
  ``CERTIFICATE_ISSUED``): opaque references and SHA-256 commitments only,
  including the SHA-256 of the exact final PDF bytes.
* the **revocation commitment** (``CERTIFICATE_REVOKED``): references, a reason
  code and the SHA-256 of the free-text reason - never the text itself.

Changing any rule here is a new schema version, never an edit of v1.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from app.blockchain.canonical import (
    CanonicalizationError,
    canonical_date,
    canonical_decimal,
    canonical_int,
    canonical_json,
    canonical_timestamp,
    sha256_hex,
)

CERTIFICATE_SCHEMA = "sl-dlrbvp/certificate-anchor/v1"
SNAPSHOT_SCHEMA = "sl-dlrbvp/certificate-snapshot/v1"
#: Template that rendered the PDF. A new layout is a new version; old
#: certificates keep the version (and the exact bytes) they were issued with.
TEMPLATE_VERSION = "pr1-certificate-v1"
ISSUANCE_INITIAL_REGISTRATION = "INITIAL_REGISTRATION"
#: PR1-M9 replacement certificates after an ownership transfer. Snapshot v2 is
#: v1 plus a ``transfer`` block; template v2 prints it. INITIAL_REGISTRATION
#: certificates keep snapshot v1 / template v1 exactly as in M8.
ISSUANCE_TRANSFER = "TRANSFER"
SNAPSHOT_SCHEMA_V2 = "sl-dlrbvp/certificate-snapshot/v2"
TEMPLATE_VERSION_V2 = "pr1-certificate-v2"
EVENT_CERTIFICATE_ISSUED = "CERTIFICATE_ISSUED"
EVENT_CERTIFICATE_REVOKED = "CERTIFICATE_REVOKED"
PROTOTYPE_NOTICE = "PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE"

REVOCATION_REASON_CODES: tuple[str, ...] = (
    "ISSUED_IN_ERROR",
    "DATA_CORRECTION_REQUIRED",
    "FRAUD_SUSPECTED",
    "SYNTHETIC_TEST",
)

#: Exactly the fields sent to ``IssueCertificate``; the chaincode refuses others.
ISSUE_INPUT_FIELDS: tuple[str, ...] = (
    "certificateSchema",
    "certificateKey",
    "eventType",
    "certificateId",
    "certificateNumber",
    "parcelId",
    "parcelRef",
    "registrationRef",
    "registrationAnchorKey",
    "registrationPayloadHash",
    "ownershipStateRef",
    "pdfSha256",
    "snapshotSha256",
    "templateVersion",
    "issuanceContext",
    "generatedAt",
)

#: Exactly the fields sent to ``RevokeCertificate``.
REVOKE_INPUT_FIELDS: tuple[str, ...] = (
    "certificateSchema",
    "certificateKey",
    "eventType",
    "certificateId",
    "revocationRef",
    "reasonCode",
    "reasonSha256",
    "revokedAt",
)

# Crockford base32 without I, L, O, U: unambiguous when read aloud or typed.
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def certificate_key_for(certificate_id: UUID | str) -> str:
    return f"cert:v1:{UUID(str(certificate_id))}"


def new_certificate_number(year: int) -> str:
    """``SLP-<year>-XXXX-XXXX``: 40 random bits, no sequence, no personal data.

    Random rather than sequential so certificate numbers cannot be enumerated
    to discover how many parcels exist. Uniqueness is enforced by a database
    constraint; the caller retries on the (negligible) chance of a collision.
    """
    body = "".join(secrets.choice(_CROCKFORD) for _ in range(8))
    return f"SLP-{year:04d}-{body[:4]}-{body[4:]}"


def new_public_verification_id() -> str:
    """Opaque QR / URL reference: 192 random bits, URL-safe, 32 characters."""
    return secrets.token_urlsafe(24)


@dataclass(frozen=True, slots=True)
class OwnerFacts:
    display_name: str
    party_type: str
    interest_type: str
    share_numerator: int
    share_denominator: int


@dataclass(frozen=True, slots=True)
class TransferCertificateFacts:
    """PR1-M9: the approved transfer a replacement certificate follows."""

    transfer_id: UUID
    transfer_ref: str
    transfer_anchor_key: str
    effective_date: date
    approved_at: datetime
    previous_certificate_number: str | None


@dataclass(frozen=True, slots=True)
class CertificateFacts:
    """Authoritative state a certificate snapshot is built from."""

    certificate_id: UUID
    certificate_number: str
    public_verification_id: str
    verification_url: str
    issuing_authority: str
    issuance_context: str
    parcel_id: UUID
    parcel_ref: str
    district_code: str
    district_name: str
    community_name: str | None
    area_sqm: Decimal
    measurement_srid: int
    land_use: str | None
    tenure_type: str | None
    registered_at: datetime
    registration_date: date
    registration_decision_id: UUID
    registration_application_ref: str
    registration_anchor_key: str
    registration_payload_hash: str
    registration_anchor_tx_id: str
    ownership_state_ref: str
    owners: tuple[OwnerFacts, ...]
    generated_at: datetime
    transfer: TransferCertificateFacts | None = None


@dataclass(frozen=True, slots=True)
class SnapshotDocument:
    snapshot: dict[str, Any]
    canonical: str
    sha256: str


def build_snapshot(facts: CertificateFacts) -> SnapshotDocument:
    if not facts.owners:
        raise CanonicalizationError("a certificate needs at least one owner of record")
    owners = [
        {
            "displayName": owner.display_name,
            "partyType": owner.party_type,
            "interestType": owner.interest_type,
            "shareNumerator": canonical_int(owner.share_numerator),
            "shareDenominator": canonical_int(owner.share_denominator),
        }
        for owner in facts.owners
    ]
    transfer_context = facts.issuance_context == ISSUANCE_TRANSFER
    if transfer_context != (facts.transfer is not None):
        raise CanonicalizationError("a TRANSFER certificate needs its transfer, and only it")
    snapshot: dict[str, Any] = {
        "snapshotSchema": SNAPSHOT_SCHEMA_V2 if transfer_context else SNAPSHOT_SCHEMA,
        "templateVersion": TEMPLATE_VERSION_V2 if transfer_context else TEMPLATE_VERSION,
        "prototypeNotice": PROTOTYPE_NOTICE,
        "issuingAuthority": facts.issuing_authority,
        "certificateId": str(facts.certificate_id),
        "certificateNumber": facts.certificate_number,
        "publicVerificationId": facts.public_verification_id,
        "verificationUrl": facts.verification_url,
        "issuanceContext": facts.issuance_context,
        "parcelId": str(facts.parcel_id),
        "parcelRef": facts.parcel_ref,
        "districtCode": facts.district_code,
        "districtName": facts.district_name,
        "communityName": facts.community_name,
        "areaSqm": canonical_decimal(facts.area_sqm),
        "measurementSrid": canonical_int(facts.measurement_srid),
        "landUse": facts.land_use,
        "tenureType": facts.tenure_type,
        "registeredAt": canonical_timestamp(facts.registered_at),
        "registrationDate": canonical_date(facts.registration_date),
        "registrationRef": str(facts.registration_decision_id),
        "registrationApplicationRef": facts.registration_application_ref,
        "registrationAnchorKey": facts.registration_anchor_key,
        "registrationPayloadHash": facts.registration_payload_hash,
        "registrationAnchorTxId": facts.registration_anchor_tx_id,
        "ownershipStateRef": facts.ownership_state_ref,
        "owners": owners,
        "generatedAt": canonical_timestamp(facts.generated_at),
    }
    if facts.transfer is not None:
        snapshot["transfer"] = {
            "transferId": str(facts.transfer.transfer_id),
            "transferRef": facts.transfer.transfer_ref,
            "transferAnchorKey": facts.transfer.transfer_anchor_key,
            "effectiveDate": canonical_date(facts.transfer.effective_date),
            "approvedAt": canonical_timestamp(facts.transfer.approved_at),
            "previousCertificateNumber": facts.transfer.previous_certificate_number,
        }
    canonical = canonical_json(snapshot)
    return SnapshotDocument(snapshot=snapshot, canonical=canonical, sha256=sha256_hex(canonical))


def issue_ledger_input(
    snapshot: dict[str, Any], snapshot_sha256: str, pdf_sha256: str
) -> dict[str, str]:
    """The ``IssueCertificate`` argument: references and commitments only."""
    certificate_id = snapshot["certificateId"]
    ledger_input = {
        "certificateSchema": CERTIFICATE_SCHEMA,
        "certificateKey": certificate_key_for(certificate_id),
        "eventType": EVENT_CERTIFICATE_ISSUED,
        "certificateId": certificate_id,
        "certificateNumber": snapshot["certificateNumber"],
        "parcelId": snapshot["parcelId"],
        "parcelRef": snapshot["parcelRef"],
        "registrationRef": snapshot["registrationRef"],
        "registrationAnchorKey": snapshot["registrationAnchorKey"],
        "registrationPayloadHash": snapshot["registrationPayloadHash"],
        "ownershipStateRef": snapshot["ownershipStateRef"],
        "pdfSha256": pdf_sha256,
        "snapshotSha256": snapshot_sha256,
        "templateVersion": snapshot["templateVersion"],
        "issuanceContext": snapshot["issuanceContext"],
        "generatedAt": snapshot["generatedAt"],
    }
    assert tuple(ledger_input) == ISSUE_INPUT_FIELDS
    return ledger_input


def revoke_ledger_input(
    *,
    certificate_id: UUID,
    revocation_ref: UUID,
    reason_code: str,
    reason: str,
    revoked_at: datetime,
) -> dict[str, str]:
    """The ``RevokeCertificate`` argument. The reason text stays off-chain."""
    if reason_code not in REVOCATION_REASON_CODES:
        raise CanonicalizationError("unsupported revocation reason code")
    ledger_input = {
        "certificateSchema": CERTIFICATE_SCHEMA,
        "certificateKey": certificate_key_for(certificate_id),
        "eventType": EVENT_CERTIFICATE_REVOKED,
        "certificateId": str(certificate_id),
        "revocationRef": str(revocation_ref),
        "reasonCode": reason_code,
        "reasonSha256": sha256_hex(reason),
        "revokedAt": canonical_timestamp(revoked_at),
    }
    assert tuple(ledger_input) == REVOKE_INPUT_FIELDS
    return ledger_input


__all__ = [
    "CERTIFICATE_SCHEMA",
    "EVENT_CERTIFICATE_ISSUED",
    "EVENT_CERTIFICATE_REVOKED",
    "ISSUANCE_INITIAL_REGISTRATION",
    "ISSUANCE_TRANSFER",
    "ISSUE_INPUT_FIELDS",
    "PROTOTYPE_NOTICE",
    "REVOCATION_REASON_CODES",
    "REVOKE_INPUT_FIELDS",
    "SNAPSHOT_SCHEMA",
    "SNAPSHOT_SCHEMA_V2",
    "TEMPLATE_VERSION",
    "TEMPLATE_VERSION_V2",
    "CertificateFacts",
    "OwnerFacts",
    "SnapshotDocument",
    "TransferCertificateFacts",
    "build_snapshot",
    "canonical_json",
    "certificate_key_for",
    "issue_ledger_input",
    "new_certificate_number",
    "new_public_verification_id",
    "revoke_ledger_input",
    "sha256_hex",
]
