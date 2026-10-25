"""PR1-M9 unit tests (no database): canonical transfer documents, determinism,
field order, null handling, absence of personal data, the v2 certificate
snapshot and template, and the adapter client's transfer calls.
"""

from __future__ import annotations

import io
import json
import re
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

import httpx
import pypdf
import pytest
from app.blockchain import certificate_canonical as cc
from app.blockchain import transfer_canonical as tc
from app.blockchain.canonical import CanonicalizationError, sha256_hex
from app.blockchain.gateway import FabricAdapterGateway, GatewayError
from app.core.config import get_settings
from app.services import certificate_render as render
from app.services import transfers as service
from pydantic import SecretStr

from tests.test_m8_certificate_unit import facts as certificate_facts

TRANSFER_ID = UUID("aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee")
PARTY = UUID("99999999-8888-4777-8666-555555555555")


def transfer_facts(**override: Any) -> tc.TransferFacts:
    base: dict[str, Any] = {
        "transfer_id": TRANSFER_ID,
        "transfer_ref": "TRF-2026-7K3M-9XQ2",
        "parcel_id": UUID("22222222-3333-4444-8555-666666666666"),
        "parcel_ref": "SL-WAU-996005",
        "registration_anchor_key": "reg:v1:33333333-4444-4555-8666-777777777777",
        "registration_payload_hash": "a" * 64,
        "previous_ownership_state_ref": "osr:v1:33333333-4444-4555-8666-777777777777",
        "previous_interest_id": UUID("44444444-5555-4666-8777-888888888888"),
        "new_interest_id": UUID("55555555-6666-4777-8888-999999999999"),
        "new_party_type": "PERSON",
        "new_party_id": PARTY,
        "interest_type": "FREEHOLD_SOLE",
        "share_numerator": 1,
        "share_denominator": 1,
        "new_interest_start_date": date(2026, 10, 25),
        "previous_certificate_id": UUID("11111111-2222-4333-8444-555555555555"),
        "decision_id": UUID("66666666-7777-4888-8999-aaaaaaaaaaaa"),
        "request_sha256": "c" * 64,
        "approved_at": datetime(2026, 10, 25, 9, 30, 0, 5, tzinfo=UTC),
        "effective_date": date(2026, 10, 25),
    }
    base.update(override)
    return tc.TransferFacts(**base)


def request_facts(**override: Any) -> tc.RequestFacts:
    base: dict[str, Any] = {
        "transfer_id": TRANSFER_ID,
        "transfer_ref": "TRF-2026-7K3M-9XQ2",
        "parcel_id": UUID("22222222-3333-4444-8555-666666666666"),
        "parcel_ref": "SL-WAU-996005",
        "from_interest_id": UUID("44444444-5555-4666-8777-888888888888"),
        "from_party_id": UUID("77777777-6666-4555-8444-333333333333"),
        "expected_ownership_state_ref": "osr:v1:33333333-4444-4555-8666-777777777777",
        "to_party_id": PARTY,
        "to_recipient_ref": "RCP-7K3M-9XQ2-AB12",
        "interest_type": "FREEHOLD_SOLE",
        "share_numerator": 1,
        "share_denominator": 1,
        "notes": None,
        "requested_at": datetime(2026, 10, 24, 8, 0, tzinfo=UTC),
    }
    base.update(override)
    return tc.RequestFacts(**base)


# ---------------------------------------------------------------------------
class TestTransferCanonical:
    def test_documents_are_deterministic_and_self_hashing(self) -> None:
        a, b = (
            tc.build_transfer_documents(transfer_facts()),
            tc.build_transfer_documents(transfer_facts()),
        )
        assert a == b
        assert a.payload_sha256 == sha256_hex(a.canonical_payload)
        assert a.ownership_state_sha256 == sha256_hex(a.ownership_state_canonical)
        assert a.anchor_key == f"xfer:v1:{TRANSFER_ID}"
        assert a.ownership_state_ref == f"osr:v1:{TRANSFER_ID}"
        payload = json.loads(a.canonical_payload)
        assert payload["ownershipStateHash"] == a.ownership_state_sha256
        assert payload["approvedAt"] == "2026-10-25T09:30:00.000005Z"
        assert payload["effectiveDate"] == "2026-10-25"
        assert (payload["shareNumerator"], payload["shareDenominator"]) == ("1", "1")

    def test_canonical_encoding_rules(self) -> None:
        docs = tc.build_transfer_documents(transfer_facts())
        payload = json.loads(docs.canonical_payload)
        # Keys sorted by code point, no whitespace, strings and nulls only.
        assert list(payload) == sorted(payload)
        assert " " not in docs.canonical_payload and "\n" not in docs.canonical_payload
        assert all(isinstance(v, str) or v is None for v in payload.values())
        state = json.loads(docs.ownership_state_canonical)
        assert state["interests"][0]["sourceEvent"] == "TRANSFER"
        assert state["ownershipStateRef"] == docs.ownership_state_ref

    def test_ledger_input_field_order_and_content(self) -> None:
        docs = tc.build_transfer_documents(transfer_facts())
        assert tuple(docs.ledger_input) == tc.TRANSFER_INPUT_FIELDS
        assert len(tc.TRANSFER_INPUT_FIELDS) == 15
        assert all(isinstance(v, str) for v in docs.ledger_input.values())
        assert docs.ledger_input["payloadHash"] == docs.payload_sha256
        assert docs.ledger_input["eventType"] == "OWNERSHIP_TRANSFER"
        assert docs.ledger_input["transferSchema"] == "sl-dlrbvp/transfer-anchor/v1"
        assert docs.ledger_input["previousCertificateKey"] == (
            "cert:v1:11111111-2222-4333-8444-555555555555"
        )
        assert json.loads(docs.ledger_input_json) == docs.ledger_input

    def test_no_previous_certificate_is_null_in_payload_and_empty_on_ledger(self) -> None:
        docs = tc.build_transfer_documents(transfer_facts(previous_certificate_id=None))
        assert json.loads(docs.canonical_payload)["previousCertificateKey"] is None
        assert docs.ledger_input["previousCertificateKey"] == ""
        assert docs.payload_sha256 != tc.build_transfer_documents(transfer_facts()).payload_sha256

    @pytest.mark.parametrize(
        "override",
        [
            {"new_party_id": UUID("12345678-1234-4234-8234-123456789012")},
            {"new_interest_start_date": date(2026, 10, 26)},
            {"approved_at": datetime(2026, 10, 25, 9, 30, 0, 6, tzinfo=UTC)},
            {"request_sha256": "d" * 64},
            {"decision_id": UUID("66666666-7777-4888-8999-bbbbbbbbbbbb")},
        ],
    )
    def test_every_fact_changes_the_commitment(self, override: dict[str, Any]) -> None:
        genuine = tc.build_transfer_documents(transfer_facts())
        assert tc.build_transfer_documents(transfer_facts(**override)).payload_sha256 != (
            genuine.payload_sha256
        )

    def test_invalid_inputs_are_refused(self) -> None:
        with pytest.raises(CanonicalizationError):
            tc.build_transfer_documents(transfer_facts(registration_payload_hash="A" * 64))
        with pytest.raises(CanonicalizationError):
            tc.build_transfer_documents(transfer_facts(request_sha256="short"))
        with pytest.raises(CanonicalizationError):
            tc.build_transfer_documents(
                transfer_facts(previous_ownership_state_ref=f"osr:v1:{TRANSFER_ID}")
            )

    def test_ledger_input_holds_no_personal_data(self) -> None:
        docs = tc.build_transfer_documents(transfer_facts())
        ledger = docs.ledger_input_json
        # The new owner is only inside the hashed ownership state, never in clear.
        assert str(PARTY) not in ledger
        for forbidden in ("displayName", "name", "phone", "email", "address", "notes"):
            assert f'"{forbidden}"' not in ledger
        assert str(PARTY) in docs.ownership_state_canonical  # hashed, kept off-chain


class TestRequestSnapshot:
    def test_request_is_deterministic_and_carries_the_notes_as_null(self) -> None:
        a, b = tc.build_request(request_facts()), tc.build_request(request_facts())
        assert a == b and a[1] == sha256_hex(a[0])
        doc = json.loads(a[0])
        assert doc["requestSchema"] == "sl-dlrbvp/transfer-request/v1"
        assert doc["notes"] is None and "notes" in doc
        assert doc["newOwnershipStateRef"] == f"osr:v1:{TRANSFER_ID}"
        with_notes = tc.build_request(request_facts(notes="Synthetic note."))
        assert with_notes[1] != a[1]

    def test_references_have_the_documented_shapes(self) -> None:
        refs = {tc.new_transfer_ref(2026) for _ in range(200)}
        assert len(refs) == 200
        shape = re.compile(r"^TRF-2026-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$")
        assert all(shape.fullmatch(r) for r in refs)
        assert tc.transfer_key_for(str(TRANSFER_ID).upper()) == f"xfer:v1:{TRANSFER_ID}"
        assert service.STATE_REF_PATTERN.fullmatch(tc.ownership_state_ref_for_transfer(TRANSFER_ID))
        assert service.normalise_code(" rcp-7k3m-9xq2-ab12 ") == "RCP-7K3M-9XQ2-AB12"
        assert service.RECIPIENT_CODE_PATTERN.fullmatch("RCP-7K3M-9XQ2-AB12")
        assert not service.RECIPIENT_CODE_PATTERN.fullmatch("RCP-7K3M-9XQ2-AB1I")  # no I


# ---------------------------------------------------------------------------
def transfer_certificate_facts(**override: Any) -> cc.CertificateFacts:
    transfer = cc.TransferCertificateFacts(
        transfer_id=TRANSFER_ID,
        transfer_ref="TRF-2026-7K3M-9XQ2",
        transfer_anchor_key=f"xfer:v1:{TRANSFER_ID}",
        effective_date=date(2026, 10, 25),
        approved_at=datetime(2026, 10, 25, 9, 30, tzinfo=UTC),
        previous_certificate_number="SLP-2026-7K3M-9XQ2",
    )
    base = certificate_facts(
        certificate_number="SLP-2026-AB12-CD34",
        issuance_context="TRANSFER",
        ownership_state_ref=f"osr:v1:{TRANSFER_ID}",
        owners=(cc.OwnerFacts("Ibrahim Synthetic Sesay", "PERSON", "FREEHOLD_SOLE", 1, 1),),
    )
    return replace(base, transfer=transfer, **override)


class TestReplacementSnapshot:
    def test_v2_snapshot_adds_only_the_transfer_block(self) -> None:
        v1 = cc.build_snapshot(certificate_facts()).snapshot
        v2 = cc.build_snapshot(transfer_certificate_facts()).snapshot
        assert v1["snapshotSchema"] == "sl-dlrbvp/certificate-snapshot/v1"
        assert v1["templateVersion"] == "pr1-certificate-v1" and "transfer" not in v1
        assert v2["snapshotSchema"] == "sl-dlrbvp/certificate-snapshot/v2"
        assert v2["templateVersion"] == "pr1-certificate-v2"
        assert v2["transfer"] == {
            "transferId": str(TRANSFER_ID),
            "transferRef": "TRF-2026-7K3M-9XQ2",
            "transferAnchorKey": f"xfer:v1:{TRANSFER_ID}",
            "effectiveDate": "2026-10-25",
            "approvedAt": "2026-10-25T09:30:00.000000Z",
            "previousCertificateNumber": "SLP-2026-7K3M-9XQ2",
        }
        assert set(v2) - set(v1) == {"transfer"}

    def test_context_and_transfer_block_must_agree(self) -> None:
        with pytest.raises(CanonicalizationError):
            cc.build_snapshot(replace(transfer_certificate_facts(), transfer=None))
        with pytest.raises(CanonicalizationError):
            cc.build_snapshot(
                replace(certificate_facts(), transfer=transfer_certificate_facts().transfer)
            )

    def test_v2_renders_the_transfer_and_v1_is_unchanged(self) -> None:
        v2 = cc.build_snapshot(transfer_certificate_facts()).snapshot
        html = render.render_html(v2)
        for required in (
            "TRF-2026-7K3M-9XQ2",
            "SLP-2026-7K3M-9XQ2",
            "PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE",
            "SL-DLRBVP Prototype Registry Authority",
        ):
            assert required in html, required
        v1 = cc.build_snapshot(certificate_facts()).snapshot
        assert "Ownership transfer" not in render.render_html(v1)
        pdf = render.render_pdf(v2)
        assert render.render_pdf(v2) == pdf  # deterministic
        flat = "".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(pdf)).pages)
        assert "TRF-2026-7K3M-9XQ2" in flat.replace(" ", "").replace("\n", "")

    def test_template_and_block_mismatch_is_refused(self) -> None:
        v2 = cc.build_snapshot(transfer_certificate_facts()).snapshot
        with pytest.raises(render.RenderError):
            render.render_html({**v2, "templateVersion": "pr1-certificate-v1"})
        with pytest.raises(render.RenderError):
            render.render_html({k: v for k, v in v2.items() if k != "transfer"})


# ---------------------------------------------------------------------------
def _gateway(handler: Any) -> FabricAdapterGateway:
    settings = get_settings().model_copy(update={"fabric_adapter_token": SecretStr("t" * 32)})
    client = httpx.AsyncClient(
        base_url="http://adapter.test", transport=httpx.MockTransport(handler)
    )
    return FabricAdapterGateway(settings, client=client)


TRANSFER_RECORD = {
    **tc.build_transfer_documents(transfer_facts()).ledger_input,
    "docType": "ownershipTransfer",
    "txId": "d" * 64,
    "txTimestamp": "2026-10-25T09:30:01.000Z",
    "submitterMspId": "NLAMSP",
}


class TestAdapterTransferClient:
    async def test_get_transfer_found_and_missing(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            assert body["function"] == "GetOwnershipTransfer"
            if body["args"] == ["xfer:v1:none"]:
                return httpx.Response(200, json={"result": json.dumps({"found": False})})
            result = {"found": True, "transfer": TRANSFER_RECORD}
            return httpx.Response(200, json={"result": json.dumps(result)})

        gw = _gateway(handler)
        found = await gw.get_transfer(TRANSFER_RECORD["transferKey"])
        assert found is not None and found.tx_id == "d" * 64
        assert found.input_fields(tc.TRANSFER_INPUT_FIELDS) == {
            k: TRANSFER_RECORD[k] for k in tc.TRANSFER_INPUT_FIELDS
        }
        assert await gw.get_transfer("xfer:v1:none") is None

    async def test_submit_parses_and_never_guesses(self) -> None:
        responses = iter(
            [
                {
                    "transactionId": "e" * 64,
                    "blockNumber": "9",
                    "validationCode": "VALID",
                    "result": json.dumps({"status": "ANCHORED", "transfer": TRANSFER_RECORD}),
                },
                {"transactionId": "f" * 64, "result": "not json"},
                {
                    "transactionId": "f" * 64,
                    "result": json.dumps({"status": "WEIRD", "transfer": TRANSFER_RECORD}),
                },
            ]
        )
        seen: list[dict[str, Any]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(json.loads(request.content))
            return httpx.Response(200, json=next(responses))

        gw = _gateway(handler)
        ok = await gw.submit_transfer("{}")
        assert ok.outcome == "ANCHORED" and ok.block_number == 9 and ok.record.tx_id == "d" * 64
        assert (seen[0]["function"], seen[0]["args"]) == ("AnchorOwnershipTransfer", ["{}"])
        for _ in range(2):
            with pytest.raises(GatewayError) as exc:
                await gw.submit_transfer("{}")
            assert exc.value.classification == "UNKNOWN_OUTCOME"
            assert exc.value.submitted == "YES" and exc.value.retryable


class TestCitizenLabels:
    def test_labels_are_plain_language(self) -> None:
        for status in ("SUBMITTED", "UNDER_REVIEW", "APPROVED", "REJECTED", "CANCELLED"):
            label = service.citizen_status_label(status)
            assert label and "ANCHOR" not in label and "Fabric" not in label
        assert service.citizen_status_label("BOGUS") == "Status unavailable"
        assert "legally" not in service.citizen_status_label("APPROVED").lower()
        assert service.citizen_certificate_label([]) == "Replacement certificate not yet issued"
        assert service.citizen_integrity_label(None) == "Integrity record not yet created"
