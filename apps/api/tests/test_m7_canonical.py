"""PR1-M7 canonical anchor payload: golden vectors and rule enforcement.

The golden strings pin docs/blockchain/CANONICAL-PAYLOAD.md. If one of these
fails, the canonical form changed: that is a new schema version, never an edit.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from app.blockchain.canonical import (
    LEDGER_INPUT_FIELDS,
    CanonicalizationError,
    InterestFacts,
    RegistrationFacts,
    anchor_id_for,
    build_anchor_documents,
    canonical_decimal,
    canonical_json,
    canonical_timestamp,
    ownership_state_ref_for,
)

PARCEL = UUID("11111111-1111-4111-8111-111111111111")
DECISION = UUID("22222222-2222-4222-8222-222222222222")
APPLICATION = UUID("33333333-3333-4333-8333-333333333333")
SURVEY = UUID("44444444-4444-4444-8444-444444444444")
REVIEW = UUID("55555555-5555-4555-8555-555555555555")
INTEREST = UUID("66666666-6666-4666-8666-666666666666")
PARTY = UUID("77777777-7777-4777-8777-777777777777")


def _facts(**override: object) -> RegistrationFacts:
    values: dict[str, object] = {
        "parcel_id": PARCEL,
        "parcel_ref": "SL-WAU-000123",
        "district_code": "WAU",
        "area_sqm": Decimal("1234.5"),
        "perimeter_m": Decimal("140.25"),
        "measurement_srid": 32628,
        "land_use": "RESIDENTIAL",
        "tenure_type": None,
        "registered_at": datetime(2026, 10, 24, 8, 30, 15, 123456, tzinfo=UTC),
        "registration_decision_id": DECISION,
        "registration_application_id": APPLICATION,
        "source_survey_id": SURVEY,
        "survey_review_id": REVIEW,
        "geometry_sha256": "a" * 64,
        "interests": (
            InterestFacts(
                interest_id=INTEREST,
                interest_type="FREEHOLD_SOLE",
                party_type="PERSON",
                party_id=PARTY,
                share_numerator=1,
                share_denominator=1,
                source_event="INITIAL_REGISTRATION",
                start_date=date(2026, 10, 24),
            ),
        ),
    }
    values.update(override)
    return RegistrationFacts(**values)  # type: ignore[arg-type]


GOLDEN_OWNERSHIP = (
    '{"interests":[{"interestId":"66666666-6666-4666-8666-666666666666",'
    '"interestType":"FREEHOLD_SOLE","partyId":"77777777-7777-4777-8777-777777777777",'
    '"partyType":"PERSON","shareDenominator":"1","shareNumerator":"1",'
    '"sourceEvent":"INITIAL_REGISTRATION","startDate":"2026-10-24"}],'
    '"ownershipSchema":"sl-dlrbvp/ownership-state/v1",'
    '"ownershipStateRef":"osr:v1:22222222-2222-4222-8222-222222222222",'
    '"parcelId":"11111111-1111-4111-8111-111111111111"}'
)
GOLDEN_OWNERSHIP_SHA256 = hashlib.sha256(GOLDEN_OWNERSHIP.encode("utf-8")).hexdigest()


def golden_payload(ownership_hash: str) -> str:
    return (
        '{"anchorId":"reg:v1:22222222-2222-4222-8222-222222222222",'
        '"anchorSchema":"sl-dlrbvp/registration-anchor/v1",'
        '"areaSqm":"1234.50","districtCode":"WAU","eventType":"INITIAL_REGISTRATION",'
        f'"geometryHash":"{"a" * 64}",'
        '"geometryHashAlgorithm":"SHA-256/EWKB-NDR/SRID4326","landUse":"RESIDENTIAL",'
        '"measurementSrid":"32628",'
        f'"ownershipStateHash":"{ownership_hash}",'
        '"ownershipStateRef":"osr:v1:22222222-2222-4222-8222-222222222222",'
        '"parcelId":"11111111-1111-4111-8111-111111111111","parcelRef":"SL-WAU-000123",'
        '"perimeterM":"140.25","registeredAt":"2026-10-24T08:30:15.123456Z",'
        '"registrationApplicationId":"33333333-3333-4333-8333-333333333333",'
        '"registrationRef":"22222222-2222-4222-8222-222222222222",'
        '"sourceSurveyId":"44444444-4444-4444-8444-444444444444",'
        '"surveyReviewId":"55555555-5555-4555-8555-555555555555","tenureType":null}'
    )


class TestGoldenVectors:
    def test_ownership_state_document_is_byte_exact(self) -> None:
        docs = build_anchor_documents(_facts())
        assert docs.ownership_state_canonical == GOLDEN_OWNERSHIP
        assert docs.ownership_state_sha256 == GOLDEN_OWNERSHIP_SHA256

    def test_registration_payload_is_byte_exact(self) -> None:
        docs = build_anchor_documents(_facts())
        expected = golden_payload(GOLDEN_OWNERSHIP_SHA256)
        assert docs.canonical_payload == expected
        assert docs.payload_sha256 == hashlib.sha256(expected.encode("utf-8")).hexdigest()

    def test_ledger_input_has_exactly_the_contract_fields(self) -> None:
        docs = build_anchor_documents(_facts())
        assert tuple(docs.ledger_input) == LEDGER_INPUT_FIELDS
        assert docs.ledger_input == {
            "anchorSchema": "sl-dlrbvp/registration-anchor/v1",
            "anchorId": "reg:v1:22222222-2222-4222-8222-222222222222",
            "eventType": "INITIAL_REGISTRATION",
            "parcelId": str(PARCEL),
            "parcelRef": "SL-WAU-000123",
            "registrationRef": str(DECISION),
            "ownershipStateRef": "osr:v1:22222222-2222-4222-8222-222222222222",
            "payloadHash": docs.payload_sha256,
            "geometryHash": "a" * 64,
            "ownershipStateHash": GOLDEN_OWNERSHIP_SHA256,
            "registeredAt": "2026-10-24T08:30:15.123456Z",
        }

    def test_ledger_input_carries_no_party_identifier_or_attribute(self) -> None:
        docs = build_anchor_documents(_facts())
        sent = docs.ledger_input_json
        for forbidden in (str(PARTY), "PERSON", "FREEHOLD_SOLE", "RESIDENTIAL", "1234.50"):
            assert forbidden not in sent


class TestDeterminism:
    def test_same_facts_same_bytes(self) -> None:
        assert build_anchor_documents(_facts()) == build_anchor_documents(_facts())

    def test_interest_order_does_not_change_the_commitment(self) -> None:
        a = InterestFacts(
            INTEREST, "FREEHOLD_JOINT", "PERSON", PARTY, 1, 2, "SEED", date(2026, 1, 1)
        )
        b = InterestFacts(
            UUID("00000000-0000-4000-8000-000000000001"),
            "FREEHOLD_JOINT",
            "INSTITUTION",
            UUID("00000000-0000-4000-8000-000000000002"),
            1,
            2,
            "SEED",
            date(2026, 1, 1),
        )
        first = build_anchor_documents(_facts(interests=(a, b)))
        second = build_anchor_documents(_facts(interests=(b, a)))
        assert first.ownership_state_sha256 == second.ownership_state_sha256

    def test_any_material_change_changes_the_payload_hash(self) -> None:
        base = build_anchor_documents(_facts()).payload_sha256
        for change in (
            {"land_use": "COMMERCIAL"},
            {"area_sqm": Decimal("1234.51")},
            {"geometry_sha256": "b" * 64},
            {"registered_at": datetime(2026, 10, 24, 8, 30, 15, 123457, tzinfo=UTC)},
            {"parcel_ref": "SL-WAU-000124"},
        ):
            assert build_anchor_documents(_facts(**change)).payload_sha256 != base, change

    def test_equivalent_timestamps_in_other_zones_are_identical(self) -> None:
        utc = datetime(2026, 10, 24, 8, 30, 15, 123456, tzinfo=UTC)
        plus_one = utc.astimezone(timezone(timedelta(hours=1)))
        assert canonical_timestamp(utc) == canonical_timestamp(plus_one)


class TestRules:
    @pytest.mark.parametrize("value", [1, 1.5, True, Decimal("1"), b"x", {1: "x"}])
    def test_non_canonical_values_are_refused(self, value: object) -> None:
        with pytest.raises(CanonicalizationError):
            canonical_json({"v": value})

    def test_non_nfc_strings_are_refused(self) -> None:
        decomposed = "Kpe\u0301"  # e + combining acute: NFD
        with pytest.raises(CanonicalizationError):
            canonical_json({"name": decomposed})

    def test_non_ascii_is_emitted_literally_as_utf8(self) -> None:
        assert canonical_json({"k": "Kpé"}) == '{"k":"Kpé"}'

    def test_null_is_explicit(self) -> None:
        assert canonical_json({"b": None, "a": "x"}) == '{"a":"x","b":null}'

    def test_naive_timestamps_are_refused(self) -> None:
        with pytest.raises(CanonicalizationError):
            canonical_timestamp(datetime(2026, 10, 24, 8, 0, 0))

    @pytest.mark.parametrize(
        ("value", "expected"),
        [(Decimal("1"), "1.00"), (Decimal("2.345"), "2.35"), ("10.5", "10.50"), (7, "7.00")],
    )
    def test_decimals_are_fixed_scale_strings(self, value: object, expected: str) -> None:
        assert canonical_decimal(value) == expected  # type: ignore[arg-type]

    def test_business_keys_are_derived_from_the_decision(self) -> None:
        assert anchor_id_for(DECISION) == f"reg:v1:{DECISION}"
        assert ownership_state_ref_for(str(DECISION)) == f"osr:v1:{DECISION}"

    def test_registration_without_ownership_is_refused(self) -> None:
        with pytest.raises(CanonicalizationError):
            build_anchor_documents(_facts(interests=()))

    def test_malformed_geometry_hash_is_refused(self) -> None:
        with pytest.raises(CanonicalizationError):
            build_anchor_documents(_facts(geometry_sha256="A" * 64))
