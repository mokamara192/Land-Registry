"""PR1-M8 certificates: database guards, issuance, idempotency, recovery, revocation,
public verification and scope boundaries.

Real PostGIS and the real WeasyPrint renderer throughout. The ledger is the
TEST-ONLY `FakeCertLedger` (chaincode 1.1.0 semantics) and storage is in
memory, so failure modes can be scripted. The same flows against the real
Fabric network and SeaweedFS are in tests/integration/test_m8_fabric_certificates.py.
"""

from __future__ import annotations

import asyncio
import dataclasses
import io
import json
from collections.abc import AsyncIterator, Iterator
from typing import Any
from uuid import UUID

import pypdf
import pytest
from app.blockchain.canonical import sha256_hex
from app.blockchain.certificate_canonical import ISSUE_INPUT_FIELDS
from app.core.config import Settings, get_settings
from app.core.security import Principal
from app.db.seed import seed
from app.repositories import certificates as repo
from app.services import anchoring, certificates, public_verification
from app.services.storage import sha256_hex as bytes_sha256
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import (
    ScratchDatabase,
    alembic,
    constraint,
    expect_db_error,
    pre_pr2_audit_schema,
    sqlstate,
)
from tests.db.m7_helpers import register_case
from tests.db.m8_helpers import FakeCertLedger, MemoryStorage
from tests.db.test_m7_anchoring import CRS, attempt, next_origin, snapshot

OFFICER = Principal(
    subject="m8-officer",
    username="m8-officer",
    email=None,
    roles=frozenset({"land_officer"}),
    client_id="m8-test",
)
ADMIN = Principal(
    subject="m8-admin",
    username="m8-admin",
    email=None,
    roles=frozenset({"national_admin"}),
    client_id="m8-test",
)
WORKER = "worker:m8-test"


def cfg(**override: Any) -> Settings:
    base = {
        "fabric_enabled": False,
        "anchor_retry_base_seconds": 0.0,
        "anchor_retry_cap_seconds": 0.0,
        "anchor_max_attempts": 20,
        "anchor_lease_seconds": 120.0,
        "public_verification_base_url": "http://verify.test",
        "public_verify_rate_per_minute": 10_000,
        "public_verify_lookup_rate_per_minute": 10_000,
        "public_pdf_check_rate_per_minute": 10_000,
    }
    base.update(override)
    return get_settings().model_copy(update=base)


@pytest.fixture(scope="module")
def m8_db(postgis_available: None) -> Iterator[ScratchDatabase]:
    db = ScratchDatabase("m8")
    db.create()
    try:
        assert alembic(db.url, "upgrade", "head").returncode == 0

        async def _seed() -> None:
            engine = create_async_engine(db.url, poolclass=NullPool)
            try:
                async with engine.begin() as c:
                    await seed(c, CRS)
            finally:
                await engine.dispose()

        asyncio.run(_seed())
        yield db
    finally:
        db.drop()


@pytest.fixture
async def factory(m8_db: ScratchDatabase) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(m8_db.url, poolclass=NullPool)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    finally:
        await engine.dispose()


async def anchored_case(
    factory: async_sessionmaker[AsyncSession], ledger: FakeCertLedger
) -> dict[str, str]:
    """A REGISTERED parcel whose M7 registration anchor is ANCHORED on `ledger`."""
    async with factory() as s, s.begin():
        case = await register_case(await s.connection(), next_origin())
    await snapshot(factory, case["parcel"])
    outcome = await attempt(factory, ledger, case["parcel"])
    assert outcome is not None and outcome.status == "ANCHORED"
    return case


async def issue(
    factory: async_sessionmaker[AsyncSession],
    ledger: FakeCertLedger,
    storage: MemoryStorage,
    parcel: str,
    key: str = "issue-key-0001",
    principal: Principal = OFFICER,
) -> certificates.IssueResult:
    async with factory() as s:
        return await certificates.issue_certificate(
            s,
            cfg(),
            ledger,
            storage,
            principal,
            UUID(parcel),
            key=key,
            process_now=False,  # type: ignore[arg-type]
        )


async def deliver(
    factory: async_sessionmaker[AsyncSession],
    ledger: FakeCertLedger,
    certificate_id: UUID,
    kind: str = "ISSUE",
) -> certificates.ProcessOutcome | None:
    """Claim and run one attempt for the certificate's commitment, as the worker does."""
    async with factory() as s:
        async with s.begin():
            event = await repo.find_ledger_event(s, certificate_id, kind)
            assert event is not None
            claimed = await repo.claim_ledger_event(
                s, worker_id=WORKER, lease_seconds=120, event_id=event.id
            )
        if claimed is None:
            return None
        return await certificates.process_claimed_event(s, cfg(), ledger, claimed, WORKER)


async def cert(
    factory: async_sessionmaker[AsyncSession], certificate_id: UUID
) -> repo.CertificateRow:
    async with factory() as s, s.begin():
        row = await repo.get_certificate(s, certificate_id)
    assert row is not None
    return row


async def issued_certificate(
    factory: async_sessionmaker[AsyncSession],
) -> tuple[dict[str, str], FakeCertLedger, MemoryStorage, repo.CertificateRow]:
    ledger, storage = FakeCertLedger(), MemoryStorage()
    case = await anchored_case(factory, ledger)
    result = await issue(factory, ledger, storage, case["parcel"])
    outcome = await deliver(factory, ledger, result.certificate.id)
    assert outcome is not None and outcome.status == "ANCHORED"
    return case, ledger, storage, await cert(factory, result.certificate.id)


async def history(factory: async_sessionmaker[AsyncSession], certificate_id: UUID) -> list[str]:
    async with factory() as s, s.begin():
        return [h.event_type for h in await repo.list_history(s, certificate_id)]


# ---------------------------------------------------------------------------
# Issuance prerequisites
# ---------------------------------------------------------------------------
class TestEligibility:
    async def test_unanchored_registration_is_refused(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        async with factory() as s, s.begin():
            case = await register_case(await s.connection(), next_origin())
        with pytest.raises(certificates.CertificateError) as exc:
            await issue(factory, ledger, storage, case["parcel"])
        assert exc.value.code == "certificate_not_eligible"
        assert "registration_not_anchored" in exc.value.details["problems"]
        async with factory() as s, s.begin():
            assert await repo.list_for_parcel(s, UUID(case["parcel"])) == []
        assert storage.objects == {}

    async def test_pending_or_failed_registration_anchor_is_refused(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        async with factory() as s, s.begin():
            case = await register_case(await s.connection(), next_origin())
        await snapshot(factory, case["parcel"])  # PENDING
        with pytest.raises(certificates.CertificateError):
            await issue(factory, ledger, storage, case["parcel"])
        ledger.submit_failures.append(FakeCertLedger.invalid())
        await attempt(factory, ledger, case["parcel"])  # FAILED_PERMANENT
        with pytest.raises(certificates.CertificateError) as exc:
            await issue(factory, ledger, storage, case["parcel"])
        assert "registration_not_anchored" in exc.value.details["problems"]

    async def test_registration_mismatch_is_refused(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        case = await anchored_case(factory, ledger)
        # Tamper the ledger copy of the registration anchor: verification is MISMATCH.
        anchor = next(a for a in ledger.anchors.values() if a["parcelId"] == case["parcel"])
        anchor["payloadHash"] = "0" * 64
        with pytest.raises(certificates.CertificateError) as exc:
            await issue(factory, ledger, storage, case["parcel"])
        assert "registration_verification_mismatch" in exc.value.details["problems"]
        assert storage.objects == {}

    async def test_ledger_unavailable_during_eligibility_is_refused(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        case = await anchored_case(factory, ledger)
        ledger.get_failures.append(FakeCertLedger.unavailable())
        with pytest.raises(certificates.CertificateError) as exc:
            await issue(factory, ledger, storage, case["parcel"])
        assert "registration_verification_ledger_unavailable" in exc.value.details["problems"]

    async def test_idempotency_key_is_required(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        case = await anchored_case(factory, ledger)
        with pytest.raises(certificates.CertificateError) as exc:
            async with factory() as s:
                await certificates.issue_certificate(
                    s,
                    cfg(),
                    ledger,
                    storage,
                    OFFICER,
                    UUID(case["parcel"]),
                    key=None,
                    process_now=False,  # type: ignore[arg-type]
                )
        assert exc.value.code == "idempotency_key_required"


# ---------------------------------------------------------------------------
# Issuance: snapshot, PDF, hash, storage, commitment, ISSUED only after anchor
# ---------------------------------------------------------------------------
class TestIssuance:
    async def test_full_issue_flow(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        case = await anchored_case(factory, ledger)
        result = await issue(factory, ledger, storage, case["parcel"])
        c = result.certificate
        assert result.created and not result.replayed
        assert c.status == "PENDING_ANCHOR" and c.issued_at is None
        pdf = storage.only_pdf()
        assert (
            pdf.startswith(b"%PDF-")
            and bytes_sha256(pdf) == c.pdf_sha256
            and len(pdf) == c.pdf_size_bytes
        )
        assert (
            c.pdf_object_key
            and c.pdf_object_key.startswith("certificates/")
            and case["parcel"] not in c.pdf_object_key
        )
        raw = "".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(pdf)).pages)
        flat = raw.replace(" ", "").replace("\n", "")
        for required in (
            "PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE",
            c.certificate_number,
            "SL-DLRBVP Prototype Registry Authority",
            c.parcel_ref,
            c.public_verification_id,
            "LEGAL VALIDATION REQUIRED",
        ):
            assert required.replace(" ", "") in flat, required
        for forbidden in (
            "National Land Commission",
            "Ministry of Lands",
            "Government of Sierra Leone",
        ):
            assert forbidden.replace(" ", "") not in flat
        # Not publicly valid while waiting for its own anchor.
        async with factory() as s:
            view = await public_verification.verify_public(
                s,
                cfg(),
                ledger,
                storage,
                lookup_type="PUBLIC_REFERENCE",
                value=c.public_verification_id,  # type: ignore[arg-type]
                client="127.0.0.1",
            )
        assert view.result == "INVALID" and view.certificate_number is None
        # Deliver: reconcile (not found) then submit -> ISSUED.
        outcome = await deliver(factory, ledger, c.id)
        assert outcome is not None and outcome.status == "ANCHORED"
        issued = await cert(factory, c.id)
        assert issued.status == "ISSUED" and issued.issued_at is not None
        on_ledger = ledger.certificates[f"cert:v1:{c.id}"]
        assert (
            on_ledger["pdfSha256"] == c.pdf_sha256
            and on_ledger["snapshotSha256"] == c.snapshot_sha256
        )
        assert set(on_ledger) == {
            *ISSUE_INPUT_FIELDS,
            "docType",
            "txId",
            "txTimestamp",
            "submitterMspId",
        }
        assert await history(factory, c.id) == [
            "PREPARED",
            "PDF_GENERATED",
            "ANCHOR_REQUESTED",
            "ISSUED",
        ]
        async with factory() as s:
            view = await public_verification.verify_public(
                s,
                cfg(),
                ledger,
                storage,
                lookup_type="PUBLIC_REFERENCE",
                value=c.public_verification_id,  # type: ignore[arg-type]
                client="127.0.0.1",
            )
        assert view.result == "VALID" and view.integrity == "MATCH"
        assert view.certificate_number == c.certificate_number and view.parcel_ref == c.parcel_ref

    async def test_snapshot_is_independent_of_later_live_changes(self, factory) -> None:  # type: ignore[no-untyped-def]
        _, _, storage, c = await issued_certificate(factory)
        before = (c.snapshot_canonical, c.pdf_sha256, storage.only_pdf())
        async with factory() as s, s.begin():
            await s.execute(
                text(
                    "UPDATE persons SET display_name = 'Renamed Synthetic Person' WHERE id = "
                    "(SELECT person_id FROM ownership_interests WHERE parcel_id = CAST(:p AS uuid) LIMIT 1)"
                ),
                {"p": str(c.parcel_id)},
            )
        after = await cert(factory, c.id)
        assert (after.snapshot_canonical, after.pdf_sha256, storage.only_pdf()) == before
        assert "Renamed Synthetic Person" not in after.snapshot_canonical

    async def test_snapshot_and_public_projection_hold_no_sensitive_fields(self, factory) -> None:  # type: ignore[no-untyped-def]
        _, ledger, storage, c = await issued_certificate(factory)
        snapshot_text = c.snapshot_canonical.lower()
        for forbidden in (
            "email",
            "phone",
            "national",
            "@",
            "contact",
            'geometry":',
            "s3",
            "objectkey",
        ):
            assert forbidden not in snapshot_text, forbidden
        async with factory() as s:
            view = await public_verification.verify_public(
                s,
                cfg(),
                ledger,
                storage,
                lookup_type="PUBLIC_REFERENCE",
                value=c.public_verification_id,  # type: ignore[arg-type]
                client="127.0.0.1",
            )
        owner = c.snapshot["owners"][0]["displayName"]
        assert view.owner_name is not None and view.owner_name != owner and "*" in view.owner_name
        dumped = json.dumps(dataclasses.asdict(view), default=str)
        for leaked in (
            owner,
            str(c.id),
            str(c.parcel_id),
            c.pdf_object_key or "x",
            "certificates/",
            "txId",
        ):
            assert leaked not in dumped
        ledger_dump = json.dumps(ledger.certificates)
        assert owner not in ledger_dump and "certificates/" not in ledger_dump

    async def test_number_and_reference_shapes(self, factory) -> None:  # type: ignore[no-untyped-def]
        _, _, _, c = await issued_certificate(factory)
        assert public_verification.CERTIFICATE_NUMBER_PATTERN.fullmatch(c.certificate_number)
        assert public_verification.PUBLIC_ID_PATTERN.fullmatch(c.public_verification_id)
        assert (
            c.snapshot["verificationUrl"] == f"http://verify.test/verify/{c.public_verification_id}"
        )


# ---------------------------------------------------------------------------
# Idempotency and concurrency
# ---------------------------------------------------------------------------
class TestIdempotency:
    async def test_double_click_and_duplicate_request_replay(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        case = await anchored_case(factory, ledger)
        first = await issue(factory, ledger, storage, case["parcel"], key="dup-key-0001")
        again = await issue(factory, ledger, storage, case["parcel"], key="dup-key-0001")
        other_key = await issue(factory, ledger, storage, case["parcel"], key="dup-key-0002")
        assert again.replayed and other_key.replayed
        assert again.certificate.id == first.certificate.id == other_key.certificate.id
        async with factory() as s, s.begin():
            assert len(await repo.list_for_parcel(s, UUID(case["parcel"]))) == 1
        assert len(storage.objects) == 1

    async def test_concurrent_issuance_creates_one_certificate(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        case = await anchored_case(factory, ledger)
        results = await asyncio.gather(
            issue(factory, ledger, storage, case["parcel"], key="race-key-0001"),
            issue(factory, ledger, storage, case["parcel"], key="race-key-0002"),
            issue(factory, ledger, storage, case["parcel"], key="race-key-0003"),
            return_exceptions=True,
        )
        ok = [r for r in results if isinstance(r, certificates.IssueResult)]
        assert len(ok) == 3, results
        assert len({r.certificate.id for r in ok}) == 1 and sum(r.created for r in ok) == 1
        async with factory() as s, s.begin():
            rows = await repo.list_for_parcel(s, UUID(case["parcel"]))
            events = await repo.list_ledger_events(s, rows[0].id)
        assert len(rows) == 1 and rows[0].status == "PENDING_ANCHOR" and len(events) == 1
        await deliver(factory, ledger, rows[0].id)
        assert ledger.cert_write_count == 1

    async def test_worker_retry_after_outage_and_unknown_outcome(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        case = await anchored_case(factory, ledger)
        c = (await issue(factory, ledger, storage, case["parcel"])).certificate
        # Outage: reconcile fails -> FAILED_RETRYABLE, still not valid, registration intact.
        ledger.cert_get_failures.append(FakeCertLedger.unavailable())
        outcome = await deliver(factory, ledger, c.id)
        assert outcome is not None and outcome.status == "FAILED_RETRYABLE"
        assert (await cert(factory, c.id)).status == "PENDING_ANCHOR"
        async with factory() as s, s.begin():
            parcel = (
                await s.execute(
                    text("SELECT status, ledger_status FROM parcels WHERE id = CAST(:p AS uuid)"),
                    {"p": case["parcel"]},
                )
            ).one()
        assert tuple(parcel) == ("REGISTERED", "ANCHORED")
        # Restored, but the commit's response is lost: the ledger HAS the certificate.
        ledger.lose_next_certificate_response = True
        outcome = await deliver(factory, ledger, c.id)
        assert outcome is not None and outcome.status == "FAILED_RETRYABLE"
        assert (
            f"cert:v1:{c.id}" in ledger.certificates
            and (await cert(factory, c.id)).status == "PENDING_ANCHOR"
        )
        # Reconciliation finds it; nothing is submitted again.
        submits_before = ledger.cert_submit_calls
        outcome = await deliver(factory, ledger, c.id)
        assert (
            outcome is not None
            and outcome.status == "ANCHORED"
            and outcome.detail == "found on ledger"
        )
        assert ledger.cert_submit_calls == submits_before and ledger.cert_write_count == 1
        final = await cert(factory, c.id)
        async with factory() as s, s.begin():
            event = await repo.find_ledger_event(s, c.id, "ISSUE")
        assert final.status == "ISSUED" and event is not None
        assert event.fabric_tx_id == ledger.certificates[f"cert:v1:{c.id}"]["txId"]

    async def test_crash_after_commit_is_reconciled_by_the_next_worker(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        case = await anchored_case(factory, ledger)
        c = (await issue(factory, ledger, storage, case["parcel"])).certificate
        # Simulate a worker that submitted and died: the ledger has it, the DB says SUBMITTED.
        async with factory() as s, s.begin():
            event = await repo.find_ledger_event(s, c.id, "ISSUE")
            assert event is not None
            claimed = await repo.claim_ledger_event(
                s, worker_id="worker:dead", lease_seconds=1, event_id=event.id
            )
            assert claimed is not None
            await repo.update_ledger_event(
                s, event.id, "worker:dead", status="SUBMITTED", attempt_count=1
            )
            await repo.insert_attempt(
                s,
                event=claimed,
                attempt_no=1,
                operation="SUBMIT",
                function="IssueCertificate",
                worker_id="worker:dead",
                correlation_id=None,
            )
        await ledger.submit_certificate("IssueCertificate", event.ledger_input)
        await asyncio.sleep(1.2)  # lease expires
        outcome = await deliver(factory, ledger, c.id)
        assert outcome is not None and outcome.status == "ANCHORED"
        assert ledger.cert_write_count == 1 and (await cert(factory, c.id)).status == "ISSUED"
        async with factory() as s, s.begin():
            attempts = await repo.list_attempts(s, event.id)
        assert [(a.attempt_no, a.operation, a.outcome) for a in attempts] == [
            (1, "SUBMIT", "ABANDONED"),
            (2, "RECONCILE", "FOUND_ON_LEDGER"),
        ]

    async def test_ledger_conflict_fails_the_certificate(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        case = await anchored_case(factory, ledger)
        c = (await issue(factory, ledger, storage, case["parcel"])).certificate
        async with factory() as s, s.begin():
            event = await repo.find_ledger_event(s, c.id, "ISSUE")
        assert event is not None
        planted = {**event.ledger_input_dict, "pdfSha256": "f" * 64}
        ledger.certificates[event.ledger_key] = ledger._record(planted, "certificateIssuance")
        outcome = await deliver(factory, ledger, c.id)
        assert outcome is not None and outcome.status == "FAILED_PERMANENT"
        failed = await cert(factory, c.id)
        assert failed.status == "FAILED" and failed.failure_class == "ANCHOR_CONFLICT"
        assert "ISSUE_FAILED" in await history(factory, c.id)


# ---------------------------------------------------------------------------
# Verification and tamper detection
# ---------------------------------------------------------------------------
class TestVerification:
    async def test_internal_verification_match_and_artefact_tamper(self, factory) -> None:  # type: ignore[no-untyped-def]
        _, ledger, storage, c = await issued_certificate(factory)
        async with factory() as s:
            v = await certificates.verify_certificate(
                s, cfg(), ledger, storage, c, principal=OFFICER, record_audit=True
            )
        assert v.result == "MATCH" and all(v.checks.values())
        assert c.pdf_object_key is not None
        storage.tamper(c.pdf_object_key, storage.only_pdf()[:-1] + b"X")
        async with factory() as s:
            v = await certificates.verify_certificate(
                s, cfg(), ledger, storage, c, principal=OFFICER, record_audit=True
            )
        assert (
            v.result == "MISMATCH"
            and v.public_status == "INVALID"
            and v.checks["storedPdfMatches"] is False
        )
        assert "VERIFICATION_MISMATCH" in await history(factory, c.id)
        with pytest.raises(certificates.CertificateError) as exc:
            async with factory() as s:
                await certificates.read_verified_pdf(s, storage, OFFICER, c)
        assert exc.value.code == "certificate_artefact_mismatch"

    async def test_ledger_commitment_tamper_and_absence(self, factory) -> None:  # type: ignore[no-untyped-def]
        _, ledger, storage, c = await issued_certificate(factory)
        key = f"cert:v1:{c.id}"
        ledger.certificates[key]["pdfSha256"] = "e" * 64
        async with factory() as s:
            v = await certificates.verify_certificate(
                s, cfg(), ledger, storage, c, principal=None, record_audit=False
            )
        assert v.result == "MISMATCH" and v.public_status == "INVALID"
        del ledger.certificates[key]
        async with factory() as s:
            v = await certificates.verify_certificate(
                s, cfg(), ledger, storage, c, principal=None, record_audit=False
            )
        assert v.result == "ANCHOR_NOT_FOUND" and v.public_status == "INVALID"
        ledger.cert_get_failures.append(FakeCertLedger.unavailable())
        async with factory() as s:
            v = await certificates.verify_certificate(
                s, cfg(), ledger, storage, c, principal=None, record_audit=False
            )
        assert v.result == "LEDGER_UNAVAILABLE" and v.public_status == "UNAVAILABLE"

    async def test_registration_no_longer_verifying_invalidates(self, factory) -> None:  # type: ignore[no-untyped-def]
        case, ledger, storage, c = await issued_certificate(factory)
        anchor = next(a for a in ledger.anchors.values() if a["parcelId"] == case["parcel"])
        anchor["geometryHash"] = "1" * 64
        async with factory() as s:
            v = await certificates.verify_certificate(
                s, cfg(), ledger, storage, c, principal=None, record_audit=False
            )
        assert v.result == "MISMATCH" and v.checks["registrationVerified"] is False

    async def test_public_pdf_check_genuine_and_tampered(self, factory) -> None:  # type: ignore[no-untyped-def]
        _, ledger, storage, c = await issued_certificate(factory)
        genuine = storage.only_pdf()

        async def check(payload: bytes, public_id: str = c.public_verification_id) -> str:
            async with factory() as s:
                return (
                    await public_verification.check_pdf(
                        s,
                        cfg(),
                        ledger,
                        storage,
                        public_id=public_id,
                        payload=payload,
                        client="127.0.0.1",  # type: ignore[arg-type]
                    )
                ).result

        assert await check(genuine) == "MATCH"
        one_byte = bytearray(genuine)
        one_byte[len(one_byte) // 2] ^= 0x01
        assert await check(bytes(one_byte)) == "MISMATCH"
        # Changed visible text: the same certificate re-rendered with another owner name
        # (text lives in compressed streams, so a raw byte search would not find it).
        from app.services.certificate_render import render_pdf

        edited = dict(
            c.snapshot, owners=[dict(c.snapshot["owners"][0], displayName="Forged Synthetic Owner")]
        )
        edited_pdf = render_pdf(edited)
        assert edited_pdf != genuine and await check(edited_pdf) == "MISMATCH"
        writer = pypdf.PdfWriter(clone_from=pypdf.PdfReader(io.BytesIO(genuine)))
        writer.add_metadata({"/Title": "Altered"})
        altered = io.BytesIO()
        writer.write(altered)
        assert await check(altered.getvalue()) == "MISMATCH"
        # A genuine PDF of another certificate against this reference.
        _, _, other_storage, _ = await issued_certificate(factory)
        assert await check(other_storage.only_pdf()) == "MISMATCH"
        # Unknown reference.
        assert await check(genuine, public_id="A" * 32) == "INVALID"

    async def test_qr_replaced_pdf_differs(self, factory) -> None:  # type: ignore[no-untyped-def]
        from app.services.certificate_render import render_pdf

        _, _, storage, c = await issued_certificate(factory)
        forged = dict(c.snapshot, verificationUrl="http://attacker.example/verify/" + "B" * 32)
        assert bytes_sha256(render_pdf(forged)) != c.pdf_sha256
        # The renderer is deterministic: the frozen snapshot reproduces the exact bytes.
        assert (
            bytes_sha256(render_pdf(c.snapshot)) == c.pdf_sha256 == bytes_sha256(storage.only_pdf())
        )

    async def test_unknown_and_malformed_public_lookups_are_generic(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        for lookup_type, value in (
            ("PUBLIC_REFERENCE", "A" * 32),
            ("PUBLIC_REFERENCE", "../../etc/passwd"),
            ("CERTIFICATE_NUMBER", "SLP-2026-AAAA-AAAA"),
            ("CERTIFICATE_NUMBER", "1 OR 1=1"),
        ):
            async with factory() as s:
                view = await public_verification.verify_public(
                    s,
                    cfg(),
                    ledger,
                    storage,
                    lookup_type=lookup_type,
                    value=value,
                    client="127.0.0.1",  # type: ignore[arg-type]
                )
            assert (
                view.result == "INVALID"
                and view.certificate_number is None
                and view.owner_name is None
            )
        async with factory() as s, s.begin():
            logged = (
                await s.execute(
                    text(
                        "SELECT count(*) FROM certificate_verifications WHERE public_result = 'INVALID'"
                    )
                )
            ).scalar()
            raw = (
                await s.execute(
                    text(
                        "SELECT count(*) FROM certificate_verifications WHERE lookup_hash LIKE '%AAAA%' "
                        "OR client_hash = '127.0.0.1'"
                    )
                )
            ).scalar()
        assert logged >= 4 and raw == 0

    async def test_rate_limit(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        public_verification.limiter.reset()
        tight = cfg(public_verify_lookup_rate_per_minute=2)
        async with factory() as s:
            for _ in range(2):
                await public_verification.verify_public(
                    s,
                    tight,
                    ledger,
                    storage,
                    lookup_type="PUBLIC_REFERENCE",
                    value="Z" * 32,
                    client="10.9.9.9",  # type: ignore[arg-type]
                )
            with pytest.raises(public_verification.RateLimited):
                await public_verification.verify_public(
                    s,
                    tight,
                    ledger,
                    storage,
                    lookup_type="PUBLIC_REFERENCE",
                    value="Z" * 32,
                    client="10.9.9.9",  # type: ignore[arg-type]
                )
        public_verification.limiter.reset()

    async def test_pdf_check_limit_counts_before_upload_read(self, factory) -> None:  # type: ignore[no-untyped-def]
        """Refused uploads (422 in the router) count, because the router limits first."""
        _, ledger, storage, c = await issued_certificate(factory)
        public_verification.limiter.reset()
        tight = cfg(public_pdf_check_rate_per_minute=2)
        async with factory() as s:
            # Two requests whose uploads the router would then refuse: they still count.
            for _ in range(2):
                await public_verification.limit_pdf_check(
                    s, tight, public_id=c.public_verification_id, client="10.8.8.8"
                )
            with pytest.raises(public_verification.RateLimited):
                await public_verification.limit_pdf_check(
                    s, tight, public_id=c.public_verification_id, client="10.8.8.8"
                )
        public_verification.limiter.reset()
        async with factory() as s:
            # A request the router already counted is not counted a second time.
            await public_verification.limit_pdf_check(
                s, tight, public_id=c.public_verification_id, client="10.8.8.9"
            )
            result = await public_verification.check_pdf(
                s,
                tight,
                ledger,
                storage,
                public_id=c.public_verification_id,
                payload=storage.only_pdf(),
                client="10.8.8.9",
                rate_limited_by_caller=True,
            )
            assert result.result == "MATCH"
            await public_verification.limit_pdf_check(
                s, tight, public_id=c.public_verification_id, client="10.8.8.9"
            )
        public_verification.limiter.reset()


# ---------------------------------------------------------------------------
# Revocation
# ---------------------------------------------------------------------------
class TestRevocation:
    async def test_revocation_flow(self, factory) -> None:  # type: ignore[no-untyped-def]
        _, ledger, storage, c = await issued_certificate(factory)
        pdf_before = storage.only_pdf()
        issuance_before = dict(ledger.certificates[f"cert:v1:{c.id}"])
        async with factory() as s:
            revoked, replayed, _ = await certificates.revoke_certificate(
                s,
                cfg(),
                ledger,
                ADMIN,
                c.id,
                reason_code="SYNTHETIC_TEST",  # type: ignore[arg-type]
                reason="Synthetic M8 test revocation.",
                key="revoke-key-0001",
                process_now=False,
            )
        assert revoked.status == "REVOKED" and not replayed and revoked.revoked_at is not None
        # Public verification says REVOKED immediately, before the ledger event is delivered.
        async with factory() as s:
            view = await public_verification.verify_public(
                s,
                cfg(),
                ledger,
                storage,
                lookup_type="CERTIFICATE_NUMBER",
                value=c.certificate_number,  # type: ignore[arg-type]
                client="127.0.0.1",
            )
        assert view.result == "REVOKED" and view.revoked_on is not None
        outcome = await deliver(factory, ledger, c.id, "REVOKE")
        assert outcome is not None and outcome.status == "ANCHORED"
        revocation = ledger.revocations[f"cert:v1:{c.id}"]
        assert revocation["reasonCode"] == "SYNTHETIC_TEST"
        assert revocation["reasonSha256"] == sha256_hex("Synthetic M8 test revocation.")
        assert "Synthetic M8 test" not in json.dumps(revocation)
        # Original artefact, snapshot and ledger issuance record are untouched.
        assert (
            storage.only_pdf() == pdf_before
            and ledger.certificates[f"cert:v1:{c.id}"] == issuance_before
        )
        after = await cert(factory, c.id)
        assert after.snapshot_canonical == c.snapshot_canonical and after.pdf_sha256 == c.pdf_sha256
        assert await history(factory, c.id) == [
            "PREPARED",
            "PDF_GENERATED",
            "ANCHOR_REQUESTED",
            "ISSUED",
            "REVOKED",
            "REVOCATION_ANCHORED",
        ]
        async with factory() as s:
            v = await certificates.verify_certificate(
                s, cfg(), ledger, storage, after, principal=ADMIN, record_audit=True
            )
        assert v.result == "REVOKED" and v.checks["ledgerRevocationConsistent"] is True
        async with factory() as s:
            result = await public_verification.check_pdf(
                s,
                cfg(),
                ledger,
                storage,
                public_id=c.public_verification_id,
                payload=pdf_before,
                client="127.0.0.1",  # type: ignore[arg-type]
            )
        assert result.result == "MATCH" and result.certificate_status == "REVOKED"

    async def test_revocation_rules(self, factory) -> None:  # type: ignore[no-untyped-def]
        _, ledger, _, c = await issued_certificate(factory)

        async def revoke(**kw: Any) -> tuple[repo.CertificateRow, bool, str | None]:
            args = {
                "reason_code": "SYNTHETIC_TEST",
                "reason": "Synthetic reason.",
                "key": "rev-key-0001",
                "process_now": False,
                **kw,
            }
            async with factory() as s:
                return await certificates.revoke_certificate(s, cfg(), ledger, ADMIN, c.id, **args)

        for bad, code in (
            ({"reason": "  "}, "reason_required"),
            ({"reason_code": "X"}, "reason_code_invalid"),
            ({"key": None}, "idempotency_key_required"),
        ):
            with pytest.raises(certificates.CertificateError) as exc:
                await revoke(**bad)
            assert exc.value.code == code
        await revoke()
        _, replayed, _ = await revoke()
        assert replayed
        with pytest.raises(certificates.CertificateError) as exc:
            await revoke(reason="A different reason.")
        assert exc.value.code == "certificate_already_revoked"

    async def test_new_certificate_after_revocation_once_ledger_confirms(self, factory) -> None:  # type: ignore[no-untyped-def]
        case, ledger, storage, c = await issued_certificate(factory)
        async with factory() as s:
            await certificates.revoke_certificate(
                s,
                cfg(),
                ledger,
                ADMIN,
                c.id,
                reason_code="ISSUED_IN_ERROR",
                reason="Synthetic error.",
                key="rev-key-0002",
                process_now=False,
            )
        with pytest.raises(certificates.CertificateError) as exc:
            await issue(factory, ledger, storage, case["parcel"], key="reissue-0001")
        assert "revocation_pending_on_ledger" in exc.value.details["problems"]
        await deliver(factory, ledger, c.id, "REVOKE")
        replacement = await issue(factory, ledger, storage, case["parcel"], key="reissue-0002")
        assert replacement.created and replacement.certificate.id != c.id
        assert (await deliver(factory, ledger, replacement.certificate.id)).status == "ANCHORED"  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
# Database guards
# ---------------------------------------------------------------------------
class TestDatabaseGuards:
    async def test_snapshot_artefact_and_lifecycle_are_immutable(self, factory) -> None:  # type: ignore[no-untyped-def]
        _, _, _, c = await issued_certificate(factory)
        for sql in (
            "UPDATE certificates SET snapshot_canonical = snapshot_canonical || ' ' WHERE id = CAST(:id AS uuid)",
            "UPDATE certificates SET certificate_number = 'SLP-2026-ZZZZ-ZZZZ' WHERE id = CAST(:id AS uuid)",
            "UPDATE certificates SET pdf_sha256 = repeat('0', 64) WHERE id = CAST(:id AS uuid)",
            "UPDATE certificates SET pdf_object_key = "
            "'certificates/2026/01/01/00000000-0000-0000-0000-000000000000.pdf' "
            "WHERE id = CAST(:id AS uuid)",
            "UPDATE certificates SET status = 'PENDING_ANCHOR' WHERE id = CAST(:id AS uuid)",
            "UPDATE certificates SET issued_at = now() - interval '1 day' WHERE id = CAST(:id AS uuid)",
            "DELETE FROM certificates WHERE id = CAST(:id AS uuid)",
            "DELETE FROM certificate_events WHERE certificate_id = CAST(:id AS uuid)",
            "UPDATE certificate_ledger_events SET ledger_input = '{}' WHERE certificate_id = CAST(:id AS uuid)",
            "UPDATE certificate_ledger_events SET status = 'PENDING' WHERE certificate_id = CAST(:id AS uuid)",
        ):
            async with factory() as s, s.begin():
                conn = await s.connection()
                exc = await expect_db_error(conn, sql, {"id": str(c.id)})
                assert sqlstate(exc) == "55000", sql

    async def test_issued_requires_confirmed_ledger_commitment(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        case = await anchored_case(factory, ledger)
        c = (await issue(factory, ledger, storage, case["parcel"])).certificate
        async with factory() as s, s.begin():
            conn = await s.connection()
            exc = await expect_db_error(
                conn,
                "UPDATE certificates SET status = 'ISSUED', issued_at = now() WHERE id = CAST(:id AS uuid)",
                {"id": str(c.id)},
            )
            assert sqlstate(exc) == "55000"

    async def test_certificate_requires_anchored_registration(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger = FakeCertLedger()
        async with factory() as s, s.begin():
            case = await register_case(await s.connection(), next_origin())
        anchor = await snapshot(factory, case["parcel"])  # PENDING, not anchored
        async with factory() as s, s.begin():
            conn = await s.connection()
            exc = await expect_db_error(
                conn,
                (
                    """
                    INSERT INTO certificates (id, certificate_number, public_verification_id,
                        certificate_schema, snapshot_schema, template_version, parcel_id,
                        registration_decision_id, registration_application_id, registration_anchor_id,
                        ownership_state_ref, snapshot_canonical, snapshot_sha256, generated_at,
                        requested_by_subject, idempotency_key, request_sha256)
                    VALUES (gen_random_uuid(), 'SLP-2026-AAAA-BBBB', repeat('a', 32),
                        'sl-dlrbvp/certificate-anchor/v1', 'sl-dlrbvp/certificate-snapshot/v1',
                        'pr1-certificate-v1', CAST(:p AS uuid), CAST(:d AS uuid), CAST(:a AS uuid),
                        CAST(:anchor AS uuid), :osr, '{}', encode(sha256('{}'::bytea), 'hex'), now(),
                        'm8-test', 'k', repeat('c', 64))
                    """
                ),
                {
                    "p": case["parcel"],
                    "d": case["decision"],
                    "a": case["app"],
                    "anchor": str(anchor.id),
                    "osr": anchor.ownership_state_ref,
                },
            )
            assert sqlstate(exc) == "55000"
        del ledger

    async def test_one_live_certificate_per_parcel_and_attempt_log_subject(self, factory) -> None:  # type: ignore[no-untyped-def]
        async with factory() as s, s.begin():
            definition = (
                await s.execute(
                    text(
                        "SELECT indexdef FROM pg_indexes WHERE indexname = 'certificates_live_per_parcel'"
                    )
                )
            ).scalar()
            conn = await s.connection()
            exc = await expect_db_error(
                conn,
                "INSERT INTO blockchain_transactions (attempt_no, operation, channel_name, chaincode_name, "
                "chaincode_function, worker_id) VALUES (1, 'SUBMIT', 'c', 'cc', 'f', 'w')",
            )
            assert constraint(exc) == "blockchain_transactions_one_subject"
        assert definition is not None and "UNIQUE" in definition and "PENDING_ANCHOR" in definition

    async def test_verification_log_is_append_only(self, factory) -> None:  # type: ignore[no-untyped-def]
        async with factory() as s:
            await public_verification.verify_public(
                s,
                cfg(),
                FakeCertLedger(),
                MemoryStorage(),
                lookup_type="PUBLIC_REFERENCE",  # type: ignore[arg-type]
                value="Q" * 32,
                client="127.0.0.1",
            )
        async with factory() as s, s.begin():
            conn = await s.connection()
            exc = await expect_db_error(conn, "DELETE FROM certificate_verifications")
            assert sqlstate(exc) == "55000"


# ---------------------------------------------------------------------------
# Scope boundaries (no PR1-M9 behaviour)
# ---------------------------------------------------------------------------
class TestNoM9SideEffects:
    async def test_issuance_and_revocation_change_no_ownership(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeCertLedger(), MemoryStorage()
        case = await anchored_case(factory, ledger)

        async def ownership() -> list[Any]:
            async with factory() as s, s.begin():
                return list(
                    (
                        await s.execute(
                            text(
                                "SELECT id, person_id, is_current, share_numerator, "
                                "share_denominator, closed_at, source_event "
                                "FROM ownership_interests WHERE parcel_id = CAST(:p AS uuid) ORDER BY id"
                            ),
                            {"p": case["parcel"]},
                        )
                    ).all()
                )

        async def counts() -> tuple[int, int]:
            async with factory() as s, s.begin():
                hist = (
                    await s.execute(
                        text(
                            "SELECT count(*) FROM ownership_history WHERE parcel_id = CAST(:p AS uuid)"
                        ),
                        {"p": case["parcel"]},
                    )
                ).scalar()
                superseded = (
                    await s.execute(
                        text("SELECT count(*) FROM certificates WHERE status = 'SUPERSEDED'")
                    )
                ).scalar()
            return hist, superseded

        before, before_counts = await ownership(), await counts()
        c = (await issue(factory, ledger, storage, case["parcel"])).certificate
        await deliver(factory, ledger, c.id)
        async with factory() as s:
            await certificates.revoke_certificate(
                s,
                cfg(),
                ledger,
                ADMIN,
                c.id,
                reason_code="SYNTHETIC_TEST",
                reason="Synthetic.",
                key="rev-key-0003",
                process_now=False,
            )
        await deliver(factory, ledger, c.id, "REVOKE")
        assert await ownership() == before and await counts() == before_counts == (
            before_counts[0],
            0,
        )
        async with factory() as s, s.begin():
            assert (
                await s.execute(text("SELECT to_regclass(:t)"), {"t": "transfers"})
            ).scalar() is None
            # PR1-M9 adds ownership_transfers; certificate issuance and revocation never
            # create a transfer.
            assert (await s.execute(text("SELECT count(*) FROM ownership_transfers"))).scalar() == 0
        events = {r["eventType"] for r in ledger.certificates.values()} | {
            r["eventType"] for r in ledger.revocations.values()
        }
        assert events <= {"CERTIFICATE_ISSUED", "CERTIFICATE_REVOKED"}


# ---------------------------------------------------------------------------
# Migration 0010 -> 0011 on a populated M7 database
# ---------------------------------------------------------------------------
class TestM8MigrationPolicy:
    def test_m8_downgrade_is_refused(self, fresh_database: ScratchDatabase) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "head").returncode == 0
        refused = alembic(url, "downgrade", "0010_m7_fabric_anchoring")
        assert refused.returncode != 0
        assert "intentionally refuses downgrade" in refused.stderr


class TestUpgradeFromM7:
    def test_populated_m7_database_upgrades_preserving_anchors(
        self, fresh_database: ScratchDatabase
    ) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "0010_m7_fabric_anchoring").returncode == 0
        tables = (
            "parcels",
            "ownership_interests",
            "ownership_history",
            "registration_decisions",
            "registration_anchors",
            "blockchain_transactions",
            "audit_events",
        )
        ledger = FakeCertLedger()

        async def populate() -> tuple[dict[str, int], list[Any]]:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.begin() as c:
                    await seed(c, CRS)
                factory = async_sessionmaker(engine, expire_on_commit=False)
                await anchored_case(factory, ledger)
                async with engine.connect() as c:
                    counts = {
                        # Table names come from the fixed tuple above, never from input.
                        t: (await c.execute(text(f"SELECT count(*) FROM {t}"))).scalar()  # noqa: S608
                        for t in tables
                    }
                    anchors = list(
                        (
                            await c.execute(
                                text(
                                    "SELECT id, anchor_key, status, fabric_tx_id, payload_sha256 "
                                    "FROM registration_anchors ORDER BY id"
                                )
                            )
                        ).all()
                    )
                return counts, anchors
            finally:
                await engine.dispose()

        # The 0010 schema predates the PR2-M1 audit context columns (0013).
        with pre_pr2_audit_schema():
            before, anchors_before = asyncio.run(populate())
        assert before["registration_anchors"] >= 1
        upgraded = alembic(url, "upgrade", "head")
        assert upgraded.returncode == 0, upgraded.stderr[-2000:]

        async def check() -> None:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as c:
                    for t, n in before.items():
                        assert (await c.execute(text(f"SELECT count(*) FROM {t}"))).scalar() == n, t  # noqa: S608
                    anchors = list(
                        (
                            await c.execute(
                                text(
                                    "SELECT id, anchor_key, status, fabric_tx_id, payload_sha256 "
                                    "FROM registration_anchors ORDER BY id"
                                )
                            )
                        ).all()
                    )
                    assert anchors == anchors_before
                    assert (
                        await c.execute(text("SELECT count(*) FROM certificates"))
                    ).scalar() == 0
                factory = async_sessionmaker(engine, expire_on_commit=False)
                anchored = [a for a in anchors_before if a.status == "ANCHORED"]
                async with factory() as s, s.begin():
                    parcel = (
                        await s.execute(
                            text(
                                "SELECT parcel_id FROM registration_anchors WHERE id = CAST(:i AS uuid)"
                            ),
                            {"i": str(anchored[0].id)},
                        )
                    ).scalar()
                async with factory() as s:
                    report = await anchoring.verify_parcel(s, cfg(), ledger, OFFICER, parcel)
                assert report.result == "MATCH"
            finally:
                await engine.dispose()

        asyncio.run(check())
