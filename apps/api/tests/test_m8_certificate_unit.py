"""PR1-M8 unit tests: canonical certificate documents, masking, QR, rendering,
status mapping, signed download links, rate limiting, settings and the adapter client.

No database, no ledger. QR codes are decoded with an independent decoder
(zxing-cpp), not by re-running the encoder.
"""

from __future__ import annotations

import io
import json
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import httpx
import pypdf
import pytest
import zxingcpp
from app.blockchain import certificate_canonical as cc
from app.blockchain.canonical import CanonicalizationError, sha256_hex
from app.blockchain.gateway import FabricAdapterGateway, GatewayError
from app.core.config import OwnerNameDisclosure, Settings, get_settings
from app.services import certificate_render as render
from app.services import certificates as service
from app.services.name_masking import graphemes, mask_name
from app.services.public_verification import SlidingWindowLimiter
from app.services.storage import sha256_hex as bytes_sha256
from PIL import Image
from pydantic import SecretStr, ValidationError


def facts(**override: Any) -> cc.CertificateFacts:
    public_id = override.pop("public_id", "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6")
    base: dict[str, Any] = {
        "certificate_id": UUID("11111111-2222-4333-8444-555555555555"),
        "certificate_number": "SLP-2026-7K3M-9XQ2",
        "public_verification_id": public_id,
        "verification_url": f"http://verify.test/verify/{public_id}",
        "issuing_authority": "SL-DLRBVP Prototype Registry Authority",
        "issuance_context": "INITIAL_REGISTRATION",
        "parcel_id": UUID("22222222-3333-4444-8555-666666666666"),
        "parcel_ref": "SL-WAU-996005",
        "district_code": "WAU",
        "district_name": "Western Area Urban",
        "community_name": "Synthetic Community",
        "area_sqm": Decimal("612.40"),
        "measurement_srid": 32628,
        "land_use": "RESIDENTIAL",
        "tenure_type": "FREEHOLD",
        "registered_at": datetime(2026, 10, 20, 9, 0, tzinfo=UTC),
        "registration_date": date(2026, 10, 20),
        "registration_decision_id": UUID("33333333-4444-4555-8666-777777777777"),
        "registration_application_ref": "APP-2026-996005",
        "registration_anchor_key": "reg:v1:33333333-4444-4555-8666-777777777777",
        "registration_payload_hash": "a" * 64,
        "registration_anchor_tx_id": "b" * 64,
        "ownership_state_ref": "osr:v1:33333333-4444-4555-8666-777777777777",
        "owners": (cc.OwnerFacts("Aminata Synthetic Kamara", "PERSON", "FREEHOLD_SOLE", 1, 1),),
        "generated_at": datetime(2026, 10, 24, 12, 0, 0, 123456, tzinfo=UTC),
    }
    base.update(override)
    return cc.CertificateFacts(**base)


# ---------------------------------------------------------------------------
class TestCanonicalDocuments:
    def test_snapshot_is_deterministic_and_self_hashing(self) -> None:
        a, b = cc.build_snapshot(facts()), cc.build_snapshot(facts())
        assert a.canonical == b.canonical and a.sha256 == b.sha256 == sha256_hex(a.canonical)
        assert json.loads(a.canonical)["snapshotSchema"] == cc.SNAPSHOT_SCHEMA
        assert a.snapshot["generatedAt"] == "2026-10-24T12:00:00.123456Z"
        assert a.snapshot["areaSqm"] == "612.40" and a.snapshot["measurementSrid"] == "32628"
        assert cc.build_snapshot(facts(certificate_number="SLP-2026-7K3M-9XQ3")).sha256 != a.sha256

    def test_snapshot_contains_no_contact_or_identity_fields(self) -> None:
        keys = set(cc.build_snapshot(facts()).snapshot)
        for forbidden in (
            "email",
            "phone",
            "nationalId",
            "address",
            "geometry",
            "objectKey",
            "contact",
        ):
            assert not any(forbidden.lower() in k.lower() for k in keys), forbidden

    def test_snapshot_requires_an_owner(self) -> None:
        with pytest.raises(CanonicalizationError):
            cc.build_snapshot(facts(owners=()))

    def test_issue_commitment_holds_references_and_hashes_only(self) -> None:
        doc = cc.build_snapshot(facts())
        ledger = cc.issue_ledger_input(doc.snapshot, doc.sha256, "c" * 64)
        assert tuple(ledger) == cc.ISSUE_INPUT_FIELDS
        assert ledger["certificateKey"] == "cert:v1:11111111-2222-4333-8444-555555555555"
        assert ledger["pdfSha256"] == "c" * 64 and ledger["snapshotSha256"] == doc.sha256
        dumped = json.dumps(ledger)
        for leaked in (
            "Aminata",
            "Western Area",
            "verify.test",
            doc.snapshot["publicVerificationId"],
        ):
            assert leaked not in dumped

    def test_revoke_commitment_hashes_the_reason(self) -> None:
        ledger = cc.revoke_ledger_input(
            certificate_id=uuid4(),
            revocation_ref=uuid4(),
            reason_code="SYNTHETIC_TEST",
            reason="Synthetic reason with a name: Aminata.",
            revoked_at=datetime.now(UTC),
        )
        assert tuple(ledger) == cc.REVOKE_INPUT_FIELDS
        assert "Aminata" not in json.dumps(ledger)
        assert ledger["reasonSha256"] == sha256_hex("Synthetic reason with a name: Aminata.")
        with pytest.raises(CanonicalizationError):
            cc.revoke_ledger_input(
                certificate_id=uuid4(),
                revocation_ref=uuid4(),
                reason_code="OTHER",
                reason="x",
                revoked_at=datetime.now(UTC),
            )

    def test_number_and_public_id_shapes_and_randomness(self) -> None:
        from app.services.public_verification import CERTIFICATE_NUMBER_PATTERN, PUBLIC_ID_PATTERN

        numbers = {cc.new_certificate_number(2026) for _ in range(500)}
        ids = {cc.new_public_verification_id() for _ in range(500)}
        assert len(numbers) == 500 and len(ids) == 500
        assert all(CERTIFICATE_NUMBER_PATTERN.fullmatch(n) for n in numbers)
        assert all(PUBLIC_ID_PATTERN.fullmatch(i) for i in ids)
        assert not any(c in n[9:] for n in numbers for c in "ILOU")


# ---------------------------------------------------------------------------
class TestMasking:
    @pytest.mark.parametrize(
        ("name", "masked"),
        [
            ("Mohamed Osman Kamara", "M****** O**** K*****"),
            ("Abu-Bakarr Sesay", "A**-B***** S****"),
            ("O'Neil Conteh", "O'N*** C*****"),
            ("A B", "A B"),
            ("  Fatmata   Sesay ", "F****** S****"),
        ],
    )
    def test_adr_0010_masking(self, name: str, masked: str) -> None:
        assert mask_name(name) == masked

    def test_fixed_and_hidden_modes(self) -> None:
        assert mask_name("Mohamed Osman Kamara", OwnerNameDisclosure.FIXED) == "M*** O*** K***"
        assert mask_name("Mohamed Osman Kamara", OwnerNameDisclosure.HIDDEN) is None
        assert mask_name("", OwnerNameDisclosure.MASKED) is None

    def test_graphemes_keep_combining_marks(self) -> None:
        decomposed = "Ade\u0301la"  # e + COMBINING ACUTE -> normalised to é
        assert graphemes(decomposed) == ["A", "d", "é", "l", "a"]
        assert graphemes("x\u0328y") == ["x\u0328", "y"]
        assert mask_name("Ade\u0301la Koroma") == "A**** K*****"


# ---------------------------------------------------------------------------
def _decode(url: str) -> list[str]:
    matrix = render.qr_matrix(url)
    scale = 6
    image = Image.new("L", (len(matrix) * scale, len(matrix) * scale), 255)
    pixels = image.load()
    assert pixels is not None
    for y, row in enumerate(matrix):
        for x, dark in enumerate(row):
            if dark:
                for dy in range(scale):
                    for dx in range(scale):
                        pixels[x * scale + dx, y * scale + dy] = 0
    return [b.text for b in zxingcpp.read_barcodes(image)]


class TestQrCode:
    def test_qr_decodes_to_exactly_the_verification_url(self) -> None:
        url = "http://verify.test/verify/A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
        assert _decode(url) == [url]

    def test_qr_svg_is_a_vector_image_without_plain_text_payload(self) -> None:
        url = "http://verify.test/verify/A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
        svg = render.qr_svg(url)
        assert svg.lstrip().startswith(("<?xml", "<svg")) and "<path" in svg and url not in svg
        assert render.qr_data_uri(url).startswith("data:image/svg+xml;base64,")


# ---------------------------------------------------------------------------
class TestRendering:
    def test_html_carries_the_mandatory_prototype_content(self) -> None:
        snapshot = cc.build_snapshot(facts()).snapshot
        html = render.render_html(snapshot)
        assert html.count("PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE") >= 2
        assert (
            "SL-DLRBVP Prototype Registry Authority" in html and "LEGAL VALIDATION REQUIRED" in html
        )
        assert render.qr_data_uri(snapshot["verificationUrl"]) in html and 'alt="QR code' in html
        for forbidden in (
            "National Land Commission",
            "Ministry of Lands",
            "Government of Sierra Leone",
        ):
            assert forbidden not in html

    def test_values_are_html_escaped(self) -> None:
        owner = cc.OwnerFacts("<script>alert(1)</script>", "PERSON", "FREEHOLD_SOLE", 1, 1)
        html = render.render_html(cc.build_snapshot(facts(owners=(owner,))).snapshot)
        assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html

    def test_pdf_is_real_and_states_the_disclaimer(self) -> None:
        snapshot = cc.build_snapshot(facts()).snapshot
        pdf = render.render_pdf(snapshot)
        assert pdf.startswith(b"%PDF-") and len(pdf) < render.MAX_RENDERED_PDF_BYTES
        reader = pypdf.PdfReader(io.BytesIO(pdf))
        flat = (
            "".join(p.extract_text() or "" for p in reader.pages).replace(" ", "").replace("\n", "")
        )
        assert "PROTOTYPE—NOTALEGALLYBINDINGLANDTITLE" in flat and "SLP-2026-7K3M-9XQ2" in flat

    def test_template_version_is_enforced(self) -> None:
        snapshot = dict(cc.build_snapshot(facts()).snapshot, templateVersion="pr1-certificate-v0")
        with pytest.raises(render.RenderError):
            render.render_html(snapshot)

    def test_any_byte_change_changes_the_hash(self) -> None:
        pdf = render.render_pdf(cc.build_snapshot(facts()).snapshot)
        flipped = bytearray(pdf)
        flipped[100] ^= 0x01
        assert bytes_sha256(pdf) != bytes_sha256(bytes(flipped))


# ---------------------------------------------------------------------------
class TestStatusMapping:
    @pytest.mark.parametrize(
        ("internal", "public"),
        [
            ("MATCH", "VALID"),
            ("MISMATCH", "INVALID"),
            ("NOT_ANCHORED", "INVALID"),
            ("ANCHOR_NOT_FOUND", "INVALID"),
            ("LEDGER_UNAVAILABLE", "UNAVAILABLE"),
            ("ARTEFACT_UNAVAILABLE", "UNAVAILABLE"),
            ("REVOKED", "REVOKED"),
            ("SUPERSEDED", "SUPERSEDED"),
        ],
    )
    def test_only_match_is_valid(self, internal: str, public: str) -> None:
        assert service.public_status_for(internal) == public  # type: ignore[arg-type]


class TestDownloadLinks:
    def test_round_trip_and_tamper(self) -> None:
        cid = uuid4()
        token, ttl = service.issue_download_token(cid, "subject-1")
        assert ttl == 120 and service.redeem_download_token(token) == cid
        body, sig = token.split(".")
        for bad in (f"{body}.{sig[:-2]}AA", f"{body}x.{sig}", "nonsense", ""):
            with pytest.raises(service.CertificateError):
                service.redeem_download_token(bad)
        assert "subject-1" not in token

    def test_expiry(self) -> None:
        token, _ = service.issue_download_token(uuid4(), "s", ttl=-1)
        with pytest.raises(service.CertificateError):
            service.redeem_download_token(token)


class TestRateLimiter:
    def test_sliding_window(self) -> None:
        limiter = SlidingWindowLimiter()
        assert all(limiter.allow("k", 3) for _ in range(3))
        assert not limiter.allow("k", 3) and limiter.allow("other", 3)


class TestSettings:
    def test_verification_base_url_validation(self) -> None:
        base = get_settings().model_dump()
        for bad in ("ftp://x", "http://user@host", "http://h/x?y=1", "not a url"):
            with pytest.raises(ValidationError):
                Settings(**{**base, "public_verification_base_url": bad})
        ok = Settings(**{**base, "public_verification_base_url": "https://verify.example/"})
        assert ok.public_verification_base_url == "https://verify.example"


# ---------------------------------------------------------------------------
def _gateway(handler: Any) -> FabricAdapterGateway:
    settings = get_settings().model_copy(update={"fabric_adapter_token": SecretStr("t" * 32)})
    client = httpx.AsyncClient(
        base_url="http://adapter.test", transport=httpx.MockTransport(handler)
    )
    return FabricAdapterGateway(settings, client=client)


RECORD = {
    "certificateKey": "cert:v1:x",
    "pdfSha256": "c" * 64,
    "txId": "d" * 64,
    "txTimestamp": "2026-10-24T12:00:00.000Z",
    "submitterMspId": "NLAMSP",
}


class TestAdapterClient:
    async def test_get_certificate_found_and_missing(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            assert body["function"] == "GetCertificate"
            if body["args"] == ["cert:v1:none"]:
                return httpx.Response(200, json={"result": json.dumps({"found": False})})
            result = {"found": True, "certificate": RECORD, "revocation": None, "status": "ISSUED"}
            return httpx.Response(200, json={"result": json.dumps(result)})

        gw = _gateway(handler)
        found = await gw.get_certificate("cert:v1:x")
        assert found is not None and found.issuance.tx_id == "d" * 64 and not found.revoked
        assert await gw.get_certificate("cert:v1:none") is None

    async def test_submit_parses_and_unknown_outcome_on_bad_result(self) -> None:
        responses = iter(
            [
                {
                    "transactionId": "e" * 64,
                    "blockNumber": "7",
                    "validationCode": "VALID",
                    "result": json.dumps({"status": "ISSUED", "certificate": RECORD}),
                },
                {"transactionId": "f" * 64, "result": "not json"},
            ]
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json=next(responses))

        gw = _gateway(handler)
        ok = await gw.submit_certificate("IssueCertificate", "{}")
        assert ok.outcome == "ISSUED" and ok.block_number == 7 and ok.record.tx_id == "d" * 64
        with pytest.raises(GatewayError) as exc:
            await gw.submit_certificate("IssueCertificate", "{}")
        assert exc.value.classification == "UNKNOWN_OUTCOME" and exc.value.submitted == "YES"
        with pytest.raises(ValueError):
            await gw.submit_certificate("AnchorRegistration", "{}")

    async def test_submit_timeout_is_unknown_outcome(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("lost", request=request)

        with pytest.raises(GatewayError) as exc:
            await _gateway(handler).submit_certificate("RevokeCertificate", "{}")
        assert exc.value.classification == "UNKNOWN_OUTCOME" and exc.value.submitted == "UNKNOWN"
