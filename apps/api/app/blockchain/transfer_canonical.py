"""Canonical ownership-transfer documents (PR1-M9).

Specification: ``docs/blockchain/TRANSFER-CANONICAL-PAYLOAD.md``. The rules are
exactly those of the M7 registration anchor (``app.blockchain.canonical``):
UTF-8, keys sorted by code point, separators ``,`` and ``:``, no whitespace,
``ensure_ascii=False``, NFC strings; only strings, ``null``, arrays and objects
(integers and shares are base-10 strings); UTC timestamps with exactly six
fractional digits (``YYYY-MM-DDTHH:MM:SS.ffffffZ``); dates ``YYYY-MM-DD``; every
hash is lowercase hex SHA-256 over the UTF-8 bytes. ``null`` is written for an
absent optional value; keys are never omitted.

Four documents, each versioned by its schema string:

* the **request snapshot** (``sl-dlrbvp/transfer-request/v1``) - what the
  current owner asked for, frozen at submission. Stays in PostgreSQL.
* the **new ownership state** (``sl-dlrbvp/ownership-state/v1``, the M7
  ownership document shape) - the interest the transfer created.
* the **transfer payload** (``sl-dlrbvp/transfer-anchor/v1``) - the full
  canonical transfer, committed on the ledger by its SHA-256 only.
* the **ledger input** - the exact ``AnchorOwnershipTransfer`` argument: opaque
  references and SHA-256 commitments only. No name, contact detail, identity
  number, address, note text, document or storage key ever appears in it.

Changing any rule is a new schema version, never an edit of v1.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

from app.blockchain.canonical import (
    OWNERSHIP_SCHEMA,
    CanonicalizationError,
    canonical_date,
    canonical_int,
    canonical_json,
    canonical_timestamp,
    sha256_hex,
)

REQUEST_SCHEMA = "sl-dlrbvp/transfer-request/v1"
TRANSFER_SCHEMA = "sl-dlrbvp/transfer-anchor/v1"
EVENT_OWNERSHIP_TRANSFER = "OWNERSHIP_TRANSFER"
FUNCTION_ANCHOR_TRANSFER = "AnchorOwnershipTransfer"
FUNCTION_GET_TRANSFER = "GetOwnershipTransfer"

#: Exactly the fields sent to ``AnchorOwnershipTransfer``; the chaincode refuses others.
TRANSFER_INPUT_FIELDS: tuple[str, ...] = (
    "transferSchema",
    "transferKey",
    "eventType",
    "transferId",
    "parcelId",
    "parcelRef",
    "registrationAnchorKey",
    "registrationPayloadHash",
    "previousOwnershipStateRef",
    "newOwnershipStateRef",
    "previousCertificateKey",
    "decisionRef",
    "ownershipStateHash",
    "payloadHash",
    "approvedAt",
)

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _uuid(value: UUID | str) -> str:
    return str(UUID(str(value)))


def transfer_key_for(transfer_id: UUID | str) -> str:
    return f"xfer:v1:{_uuid(transfer_id)}"


def ownership_state_ref_for_transfer(transfer_id: UUID | str) -> str:
    """The ownership state a transfer creates is identified by the transfer itself."""
    return f"osr:v1:{_uuid(transfer_id)}"


def new_transfer_ref(year: int) -> str:
    """``TRF-<year>-XXXX-XXXX``: 40 random bits, not sequential, no personal data."""
    body = "".join(secrets.choice(_CROCKFORD) for _ in range(8))
    return f"TRF-{year:04d}-{body[:4]}-{body[4:]}"


# ---------------------------------------------------------------------------
# Request snapshot
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class RequestFacts:
    transfer_id: UUID
    transfer_ref: str
    parcel_id: UUID
    parcel_ref: str
    from_interest_id: UUID
    from_party_id: UUID
    expected_ownership_state_ref: str
    to_party_id: UUID
    to_recipient_ref: str
    interest_type: str
    share_numerator: int
    share_denominator: int
    notes: str | None
    requested_at: datetime


def request_document(facts: RequestFacts) -> dict[str, Any]:
    return {
        "requestSchema": REQUEST_SCHEMA,
        "transferId": _uuid(facts.transfer_id),
        "transferRef": facts.transfer_ref,
        "parcelId": _uuid(facts.parcel_id),
        "parcelRef": facts.parcel_ref,
        "fromInterestId": _uuid(facts.from_interest_id),
        "fromPartyId": _uuid(facts.from_party_id),
        "expectedOwnershipStateRef": facts.expected_ownership_state_ref,
        "newOwnershipStateRef": ownership_state_ref_for_transfer(facts.transfer_id),
        "toPartyId": _uuid(facts.to_party_id),
        "toRecipientRef": facts.to_recipient_ref,
        "interestType": facts.interest_type,
        "shareNumerator": canonical_int(facts.share_numerator),
        "shareDenominator": canonical_int(facts.share_denominator),
        "notes": facts.notes,
        "requestedAt": canonical_timestamp(facts.requested_at),
    }


def build_request(facts: RequestFacts) -> tuple[str, str]:
    """(canonical request JSON, its SHA-256)."""
    canonical = canonical_json(request_document(facts))
    return canonical, sha256_hex(canonical)


# ---------------------------------------------------------------------------
# Approved transfer -> ownership state, payload and ledger input
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class TransferFacts:
    """Authoritative approved-transfer state read from PostgreSQL."""

    transfer_id: UUID
    transfer_ref: str
    parcel_id: UUID
    parcel_ref: str
    registration_anchor_key: str
    registration_payload_hash: str
    previous_ownership_state_ref: str
    previous_interest_id: UUID
    new_interest_id: UUID
    new_party_type: str
    new_party_id: UUID
    interest_type: str
    share_numerator: int
    share_denominator: int
    new_interest_start_date: date
    previous_certificate_id: UUID | None
    decision_id: UUID
    request_sha256: str
    approved_at: datetime
    effective_date: date


@dataclass(frozen=True, slots=True)
class TransferDocuments:
    anchor_key: str
    ownership_state_ref: str
    ownership_state_canonical: str
    ownership_state_sha256: str
    canonical_payload: str
    payload_sha256: str
    ledger_input: dict[str, str]

    @property
    def ledger_input_json(self) -> str:
        return canonical_json(self.ledger_input)


def _require_hash(value: str, field: str) -> str:
    if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise CanonicalizationError(f"{field} must be lowercase hex SHA-256")
    return value


def new_ownership_state_document(facts: TransferFacts) -> dict[str, Any]:
    """Same shape as the M7 ownership document, for the state the transfer created."""
    return {
        "ownershipSchema": OWNERSHIP_SCHEMA,
        "ownershipStateRef": ownership_state_ref_for_transfer(facts.transfer_id),
        "parcelId": _uuid(facts.parcel_id),
        "interests": [
            {
                "interestId": _uuid(facts.new_interest_id),
                "interestType": facts.interest_type,
                "partyId": _uuid(facts.new_party_id),
                "partyType": facts.new_party_type,
                "shareDenominator": canonical_int(facts.share_denominator),
                "shareNumerator": canonical_int(facts.share_numerator),
                "sourceEvent": "TRANSFER",
                "startDate": canonical_date(facts.new_interest_start_date),
            }
        ],
    }


def certificate_key_for(certificate_id: UUID | str) -> str:
    return f"cert:v1:{_uuid(certificate_id)}"


def build_transfer_documents(facts: TransferFacts) -> TransferDocuments:
    _require_hash(facts.registration_payload_hash, "registration_payload_hash")
    _require_hash(facts.request_sha256, "request_sha256")
    if facts.previous_ownership_state_ref == ownership_state_ref_for_transfer(facts.transfer_id):
        raise CanonicalizationError("a transfer cannot start from the state it creates")
    ownership_canonical = canonical_json(new_ownership_state_document(facts))
    ownership_hash = sha256_hex(ownership_canonical)
    key = transfer_key_for(facts.transfer_id)
    new_ref = ownership_state_ref_for_transfer(facts.transfer_id)
    previous_certificate = (
        certificate_key_for(facts.previous_certificate_id)
        if facts.previous_certificate_id is not None
        else None
    )
    approved_at = canonical_timestamp(facts.approved_at)
    payload = {
        "transferSchema": TRANSFER_SCHEMA,
        "transferKey": key,
        "eventType": EVENT_OWNERSHIP_TRANSFER,
        "transferId": _uuid(facts.transfer_id),
        "transferRef": facts.transfer_ref,
        "parcelId": _uuid(facts.parcel_id),
        "parcelRef": facts.parcel_ref,
        "registrationAnchorKey": facts.registration_anchor_key,
        "registrationPayloadHash": facts.registration_payload_hash,
        "previousOwnershipStateRef": facts.previous_ownership_state_ref,
        "previousInterestId": _uuid(facts.previous_interest_id),
        "newOwnershipStateRef": new_ref,
        "newInterestId": _uuid(facts.new_interest_id),
        "interestType": facts.interest_type,
        "shareNumerator": canonical_int(facts.share_numerator),
        "shareDenominator": canonical_int(facts.share_denominator),
        "previousCertificateKey": previous_certificate,
        "decisionRef": _uuid(facts.decision_id),
        "requestSha256": facts.request_sha256,
        "approvedAt": approved_at,
        "effectiveDate": canonical_date(facts.effective_date),
        "ownershipStateHash": ownership_hash,
    }
    canonical_payload = canonical_json(payload)
    payload_hash = sha256_hex(canonical_payload)
    ledger_input = {
        "transferSchema": TRANSFER_SCHEMA,
        "transferKey": key,
        "eventType": EVENT_OWNERSHIP_TRANSFER,
        "transferId": payload["transferId"],
        "parcelId": payload["parcelId"],
        "parcelRef": facts.parcel_ref,
        "registrationAnchorKey": facts.registration_anchor_key,
        "registrationPayloadHash": facts.registration_payload_hash,
        "previousOwnershipStateRef": facts.previous_ownership_state_ref,
        "newOwnershipStateRef": new_ref,
        # The ledger input is strings only: "no previous certificate" is "".
        "previousCertificateKey": previous_certificate or "",
        "decisionRef": payload["decisionRef"],
        "ownershipStateHash": ownership_hash,
        "payloadHash": payload_hash,
        "approvedAt": approved_at,
    }
    assert tuple(ledger_input) == TRANSFER_INPUT_FIELDS
    return TransferDocuments(
        anchor_key=key,
        ownership_state_ref=new_ref,
        ownership_state_canonical=ownership_canonical,
        ownership_state_sha256=ownership_hash,
        canonical_payload=canonical_payload,
        payload_sha256=payload_hash,
        ledger_input=ledger_input,
    )


__all__ = [
    "EVENT_OWNERSHIP_TRANSFER",
    "FUNCTION_ANCHOR_TRANSFER",
    "FUNCTION_GET_TRANSFER",
    "REQUEST_SCHEMA",
    "TRANSFER_INPUT_FIELDS",
    "TRANSFER_SCHEMA",
    "RequestFacts",
    "TransferDocuments",
    "TransferFacts",
    "build_request",
    "build_transfer_documents",
    "certificate_key_for",
    "new_ownership_state_document",
    "new_transfer_ref",
    "ownership_state_ref_for_transfer",
    "request_document",
    "transfer_key_for",
]
