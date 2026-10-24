"""Deterministic canonical payload for registration anchors (PR1-M7).

The full specification is `docs/blockchain/CANONICAL-PAYLOAD.md`. In short:

* Canonical JSON: UTF-8, object keys sorted by code point, separators `,` and
  `:`, no insignificant whitespace, non-ASCII characters emitted literally
  (``ensure_ascii=False``). Strings must already be Unicode NFC.
* Only strings, ``null``, arrays and objects. Numbers and booleans are refused:
  decimal quantities are fixed-scale strings (``"1234.50"``) and integers are
  base-10 strings, so no float formatting can differ between implementations.
* ``null`` is written explicitly for an absent optional value; keys are never
  omitted, so the field set is fixed per schema version.
* Timestamps are UTC, microsecond precision, ``YYYY-MM-DDTHH:MM:SS.ffffffZ``.
  Dates are ``YYYY-MM-DD``.
* Geometry is committed as ``SHA-256(ST_AsEWKB(geometry, 'NDR'))`` of the
  authoritative registered parcel geometry, computed in PostGIS.
* Ownership is committed as the SHA-256 of a separate canonical ownership-state
  document whose only party data are opaque database identifiers. No name,
  contact detail or document appears in either document, and only the hashes
  and opaque references are sent to the ledger.
* Every hash is lowercase hexadecimal SHA-256 over the UTF-8 bytes.

Changing any rule here is a new schema version, never an edit of v1: anchors
already on the ledger must stay verifiable.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

ANCHOR_SCHEMA = "sl-dlrbvp/registration-anchor/v1"
OWNERSHIP_SCHEMA = "sl-dlrbvp/ownership-state/v1"
GEOMETRY_HASH_ALGORITHM = "SHA-256/EWKB-NDR/SRID4326"
EVENT_INITIAL_REGISTRATION = "INITIAL_REGISTRATION"

#: Exactly the fields sent to `AnchorRegistration`; the chaincode refuses others.
LEDGER_INPUT_FIELDS: tuple[str, ...] = (
    "anchorSchema",
    "anchorId",
    "eventType",
    "parcelId",
    "parcelRef",
    "registrationRef",
    "ownershipStateRef",
    "payloadHash",
    "geometryHash",
    "ownershipStateHash",
    "registeredAt",
)


class CanonicalizationError(ValueError):
    """A value cannot be represented in the canonical form."""


# ---------------------------------------------------------------------------
# Primitive rules
# ---------------------------------------------------------------------------
def _check(value: Any, path: str) -> None:
    if value is None:
        return
    if isinstance(value, bool):  # bool before str/int: bool is an int subclass
        raise CanonicalizationError(f"{path}: booleans are not canonical; use a string")
    if isinstance(value, str):
        if not unicodedata.is_normalized("NFC", value):
            raise CanonicalizationError(f"{path}: string is not Unicode NFC")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _check(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise CanonicalizationError(f"{path}: object keys must be strings")
            _check(key, f"{path}.<key>")
            _check(item, f"{path}.{key}")
        return
    raise CanonicalizationError(
        f"{path}: {type(value).__name__} is not canonical; convert it to a string"
    )


def canonical_json(value: Any) -> str:
    """Serialise `value` canonically. Raises for any non-canonical value."""
    _check(value, "$")
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_timestamp(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise CanonicalizationError("timestamps must be timezone-aware")
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def canonical_date(value: date) -> str:
    if isinstance(value, datetime):
        raise CanonicalizationError("a date field must not carry a time")
    return value.isoformat()


def canonical_decimal(value: Decimal | int | str, places: int = 2) -> str:
    quantum = Decimal(1).scaleb(-places)
    # Half away from zero, as PostgreSQL rounds numeric. Stored values are
    # already numeric(…, 2), so this only matters for out-of-band callers.
    number = Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP)
    if not number.is_finite():
        raise CanonicalizationError("decimal values must be finite")
    return format(number, "f")


def canonical_int(value: int) -> str:
    if isinstance(value, bool) or not isinstance(value, int):
        raise CanonicalizationError("integer fields must be int")
    return str(value)


def _uuid(value: UUID | str) -> str:
    return str(UUID(str(value)))


def anchor_id_for(registration_decision_id: UUID | str) -> str:
    """Business key on the ledger: one anchor per registration decision."""
    return f"reg:v1:{_uuid(registration_decision_id)}"


def ownership_state_ref_for(registration_decision_id: UUID | str) -> str:
    return f"osr:v1:{_uuid(registration_decision_id)}"


# ---------------------------------------------------------------------------
# Registration facts -> canonical documents
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class InterestFacts:
    interest_id: UUID
    interest_type: str
    party_type: str  # PERSON | INSTITUTION
    party_id: UUID
    share_numerator: int
    share_denominator: int
    source_event: str
    start_date: date


@dataclass(frozen=True, slots=True)
class RegistrationFacts:
    """Authoritative registration state read from PostgreSQL/PostGIS."""

    parcel_id: UUID
    parcel_ref: str
    district_code: str
    area_sqm: Decimal
    perimeter_m: Decimal
    measurement_srid: int
    land_use: str | None
    tenure_type: str | None
    registered_at: datetime
    registration_decision_id: UUID
    registration_application_id: UUID
    source_survey_id: UUID
    survey_review_id: UUID
    geometry_sha256: str
    interests: tuple[InterestFacts, ...]


@dataclass(frozen=True, slots=True)
class AnchorDocuments:
    """Immutable anchoring snapshot derived from `RegistrationFacts`."""

    anchor_id: str
    ownership_state_ref: str
    ownership_state_canonical: str
    ownership_state_sha256: str
    canonical_payload: str
    payload_sha256: str
    geometry_sha256: str
    registered_at: str
    ledger_input: dict[str, str]

    @property
    def ledger_input_json(self) -> str:
        return canonical_json(self.ledger_input)


def ownership_state_document(facts: RegistrationFacts) -> dict[str, Any]:
    interests = sorted(facts.interests, key=lambda i: str(i.interest_id))
    return {
        "ownershipSchema": OWNERSHIP_SCHEMA,
        "ownershipStateRef": ownership_state_ref_for(facts.registration_decision_id),
        "parcelId": _uuid(facts.parcel_id),
        "interests": [
            {
                "interestId": _uuid(i.interest_id),
                "interestType": i.interest_type,
                "partyId": _uuid(i.party_id),
                "partyType": i.party_type,
                "shareDenominator": canonical_int(i.share_denominator),
                "shareNumerator": canonical_int(i.share_numerator),
                "sourceEvent": i.source_event,
                "startDate": canonical_date(i.start_date),
            }
            for i in interests
        ],
    }


def _require_hash(value: str, field: str) -> str:
    if len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
        raise CanonicalizationError(f"{field} must be lowercase hex SHA-256")
    return value


def build_anchor_documents(facts: RegistrationFacts) -> AnchorDocuments:
    if not facts.interests:
        raise CanonicalizationError("a registration anchor needs at least one ownership interest")
    geometry_hash = _require_hash(facts.geometry_sha256, "geometry_sha256")
    ownership_canonical = canonical_json(ownership_state_document(facts))
    ownership_hash = sha256_hex(ownership_canonical)
    anchor_id = anchor_id_for(facts.registration_decision_id)
    ownership_ref = ownership_state_ref_for(facts.registration_decision_id)
    registered_at = canonical_timestamp(facts.registered_at)

    payload = {
        "anchorSchema": ANCHOR_SCHEMA,
        "anchorId": anchor_id,
        "areaSqm": canonical_decimal(facts.area_sqm),
        "districtCode": facts.district_code,
        "eventType": EVENT_INITIAL_REGISTRATION,
        "geometryHash": geometry_hash,
        "geometryHashAlgorithm": GEOMETRY_HASH_ALGORITHM,
        "landUse": facts.land_use,
        "measurementSrid": canonical_int(facts.measurement_srid),
        "ownershipStateHash": ownership_hash,
        "ownershipStateRef": ownership_ref,
        "parcelId": _uuid(facts.parcel_id),
        "parcelRef": facts.parcel_ref,
        "perimeterM": canonical_decimal(facts.perimeter_m),
        "registeredAt": registered_at,
        "registrationApplicationId": _uuid(facts.registration_application_id),
        "registrationRef": _uuid(facts.registration_decision_id),
        "sourceSurveyId": _uuid(facts.source_survey_id),
        "surveyReviewId": _uuid(facts.survey_review_id),
        "tenureType": facts.tenure_type,
    }
    canonical_payload = canonical_json(payload)
    payload_hash = sha256_hex(canonical_payload)
    ledger_input = {
        "anchorSchema": ANCHOR_SCHEMA,
        "anchorId": anchor_id,
        "eventType": EVENT_INITIAL_REGISTRATION,
        "parcelId": payload["parcelId"],
        "parcelRef": facts.parcel_ref,
        "registrationRef": payload["registrationRef"],
        "ownershipStateRef": ownership_ref,
        "payloadHash": payload_hash,
        "geometryHash": geometry_hash,
        "ownershipStateHash": ownership_hash,
        "registeredAt": registered_at,
    }
    assert tuple(ledger_input) == LEDGER_INPUT_FIELDS
    return AnchorDocuments(
        anchor_id=anchor_id,
        ownership_state_ref=ownership_ref,
        ownership_state_canonical=ownership_canonical,
        ownership_state_sha256=ownership_hash,
        canonical_payload=canonical_payload,
        payload_sha256=payload_hash,
        geometry_sha256=geometry_hash,
        registered_at=registered_at,
        ledger_input=ledger_input,
    )
