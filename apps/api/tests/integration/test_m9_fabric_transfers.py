"""PR1-M9 integration against the REAL development Fabric network and REAL SeaweedFS.

Runs inside the API container on the compose network. A registered, anchored
parcel with an issued certificate is transferred: officer approval, the
``AnchorOwnershipTransfer`` commit on the deployed landregistry 1.2.0 chaincode,
the previous certificate's supersession on the ledger, and the replacement
certificate issued through the M8 pipeline. Nothing is simulated; the only
wrapper (`LosingTransferGateway`) forwards to the real gateway and discards one
reply after a real commit.

Also proves the M7/M8 regression after the 1.2.0 upgrade: the LIVE database's
anchored registrations and issued certificates still verify MATCH.

Skips when the adapter is not reachable. Records are synthetic.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator, Iterator
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from app.blockchain.gateway import FabricAdapterGateway, GatewayError, TransferSubmitResult
from app.blockchain.transfer_canonical import TRANSFER_INPUT_FIELDS
from app.core.config import Settings, get_settings
from app.core.security import Principal
from app.db.seed import seed
from app.gis.crs import MeasurementCrs
from app.repositories import anchoring as anchor_repo
from app.repositories import certificates as cert_repo
from app.repositories import transfers as repo
from app.services import anchoring, certificates, public_verification, transfers
from app.services.storage import ObjectStorageService, StorageBucket
from app.services.storage import sha256_hex as bytes_sha256
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import ScratchDatabase, _postgis_reachable, alembic
from tests.db.m7_helpers import register_case
from tests.db.m9_helpers import add_citizen, link_owner

Factory = async_sessionmaker[AsyncSession]
CRS = MeasurementCrs(4326, 32628, -18.0, -12.0)
OFFICER = Principal(
    subject="m9-integration-officer",
    username="m9-integration-officer",
    email=None,
    roles=frozenset({"land_officer"}),
    client_id="m9-integration",
)
WORKER = "worker:m9-integration"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
RECORD_META = {"docType", "txId", "txTimestamp", "submitterMspId"}
_slot = iter(range(10_000))


def origin() -> tuple[float, float]:
    # A strip used only by this module's scratch database.
    return (round(-13.2600 + next(_slot) * 0.0005, 7), 8.4100)


def cfg() -> Settings:
    return get_settings().model_copy(
        update={
            "fabric_enabled": True,
            "anchor_retry_base_seconds": 0.0,
            "anchor_retry_cap_seconds": 0.0,
            "public_verify_rate_per_minute": 10_000,
            "public_verify_lookup_rate_per_minute": 10_000,
            "public_pdf_check_rate_per_minute": 10_000,
        }
    )


def citizen(subject: str) -> Principal:
    return Principal(
        subject=subject,
        username=subject,
        email=None,
        roles=frozenset({"citizen"}),
        client_id="m9-integration",
    )


@pytest.fixture(scope="module")
def gateway_settings() -> Settings:
    settings = cfg()
    token = settings.fabric_adapter_token.get_secret_value()
    if len(token) < 24:
        pytest.skip("FABRIC_ADAPTER_TOKEN not configured; Fabric integration skipped.")
    try:
        r = httpx.get(
            f"{settings.fabric_adapter_url}/v1/health",
            headers={"Authorization": f"Bearer {token}"},
            timeout=15,
        )
    except httpx.HTTPError as exc:
        pytest.skip(f"Fabric adapter unreachable ({type(exc).__name__}); integration skipped.")
    if r.status_code != 200:
        pytest.skip(f"Fabric adapter not healthy (HTTP {r.status_code}); integration skipped.")
    return settings


@pytest.fixture
async def gateway(gateway_settings: Settings) -> AsyncIterator[FabricAdapterGateway]:
    gw = FabricAdapterGateway(gateway_settings)
    try:
        yield gw
    finally:
        await gw.aclose()


@pytest.fixture(scope="module")
def storage(gateway_settings: Settings) -> ObjectStorageService:
    return ObjectStorageService(gateway_settings)


@pytest.fixture(scope="module")
def ledger_db(gateway_settings: Settings) -> Iterator[ScratchDatabase]:
    if not _postgis_reachable():
        pytest.skip("PostGIS not reachable")
    db = ScratchDatabase("m9f")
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
async def factory(ledger_db: ScratchDatabase) -> AsyncIterator[Factory]:
    transfers.recipient_limiter.reset()
    engine = create_async_engine(ledger_db.url, poolclass=NullPool)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# Builders (every ledger call goes to the real network)
# ---------------------------------------------------------------------------
async def certified_case(
    factory: Factory, gw: Any, storage: ObjectStorageService
) -> dict[str, Any]:
    """REGISTERED + ANCHORED on Fabric + ISSUED certificate, with owner and recipient profiles."""
    tag = uuid4().hex[:8]
    async with factory() as s, s.begin():
        conn = await s.connection()
        reg = await register_case(conn, origin())
        owner = await link_owner(conn, reg["app"], f"m9-int-owner-{tag}")
        recipient = await add_citizen(conn, f"m9-int-recipient-{tag}", "Synthetic Recipient Int")
    async with factory() as s:
        await anchoring.request_anchor(s, cfg(), OFFICER, UUID(reg["parcel"]))
    async with factory() as s:
        async with s.begin():
            current = await anchor_repo.find_anchor_for_parcel(s, UUID(reg["parcel"]))
            assert current is not None
            claimed = await anchor_repo.claim(
                s, worker_id=WORKER, lease_seconds=120, anchor_id=current.id
            )
        assert claimed is not None
        outcome = await anchoring.process_claimed(s, cfg(), gw, claimed, WORKER)
    assert outcome.status == "ANCHORED", outcome
    async with factory() as s:
        issued = await certificates.issue_certificate(
            s,
            cfg(),
            gw,
            storage,
            OFFICER,
            UUID(reg["parcel"]),
            key=f"m9-int-{tag}",
            process_now=False,
        )
    assert (await deliver_certificate(factory, gw, issued.certificate.id)).status == "ANCHORED"
    return {
        "reg": reg,
        "parcel": reg["parcel"],
        "owner": owner,
        "recipient": recipient,
        "certificate": issued.certificate.id,
    }


async def deliver_certificate(
    factory: Factory, gw: Any, certificate_id: UUID
) -> certificates.ProcessOutcome:
    async with factory() as s:
        async with s.begin():
            event = await cert_repo.find_ledger_event(s, certificate_id, "ISSUE")
            assert event is not None
            claimed = await cert_repo.claim_ledger_event(
                s, worker_id=WORKER, lease_seconds=120, event_id=event.id
            )
        assert claimed is not None
        return await certificates.process_claimed_event(s, cfg(), gw, claimed, WORKER)


async def approved_transfer(
    factory: Factory, gw: Any, storage: ObjectStorageService, case: dict[str, Any]
) -> repo.TransferRow:
    async with factory() as s, s.begin():
        ownership = await repo.parcel_ownership(s, UUID(case["parcel"]))
    assert ownership is not None and ownership.current_state_ref is not None
    async with factory() as s:
        requested = await transfers.request_transfer(
            s,
            cfg(),
            citizen(case["owner"]["subject"]),
            parcel_id=UUID(case["parcel"]),
            recipient_code=case["recipient"]["code"],
            expected_ownership_state_ref=ownership.current_state_ref,
            notes="Synthetic M9 integration transfer.",
            key=f"m9-int-req-{uuid4().hex}",
        )
    async with factory() as s:
        reviewed = await transfers.start_review(
            s, OFFICER, requested.transfer.id, expected_version=requested.transfer.version
        )
    async with factory() as s:
        decided = await transfers.approve_transfer(
            s,
            cfg(),
            gw,
            storage,
            OFFICER,
            reviewed.id,
            expected_version=reviewed.version,
            approval_note="Synthetic integration approval.",
            internal_note=None,
            key=f"m9-int-apr-{uuid4().hex}",
            process_now=False,
        )
    assert decided.transfer.status == "APPROVED"
    assert decided.decision.registration_check == "MATCH"
    return decided.transfer


async def deliver_transfer(
    factory: Factory, gw: Any, transfer_id: UUID
) -> transfers.ProcessOutcome:
    async with factory() as s:
        async with s.begin():
            anchor = await repo.find_anchor(s, transfer_id)
            assert anchor is not None
            claimed = await repo.claim_anchor(
                s, worker_id=WORKER, lease_seconds=120, anchor_id=anchor.id
            )
        assert claimed is not None
        return await transfers.process_claimed_anchor(s, cfg(), gw, claimed, WORKER)


async def anchor_of(factory: Factory, transfer_id: UUID) -> repo.TransferAnchorRow:
    async with factory() as s, s.begin():
        anchor = await repo.find_anchor(s, transfer_id)
    assert anchor is not None
    return anchor


async def certificate(factory: Factory, certificate_id: UUID) -> cert_repo.CertificateRow:
    async with factory() as s, s.begin():
        row = await cert_repo.get_certificate(s, certificate_id)
    assert row is not None
    return row


async def public(
    factory: Factory, gw: Any, storage: ObjectStorageService, public_id: str
) -> public_verification.PublicCertificateView:
    async with factory() as s:
        return await public_verification.verify_public(
            s,
            cfg(),
            gw,
            storage,
            lookup_type="PUBLIC_REFERENCE",
            value=public_id,
            client="127.0.0.1",
        )


class LosingTransferGateway:
    """Forwards to the REAL gateway, then drops one transfer reply after a real commit."""

    def __init__(self, real: FabricAdapterGateway) -> None:
        self.real = real
        self.channel = real.channel
        self.chaincode = real.chaincode
        self.lose = True
        self.committed: TransferSubmitResult | None = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self.real, name)

    async def submit_transfer(self, ledger_input_json: str) -> TransferSubmitResult:
        result = await self.real.submit_transfer(ledger_input_json)
        if self.lose:
            self.lose = False
            self.committed = result
            raise GatewayError(
                "UNKNOWN_OUTCOME",
                retryable=True,
                submitted="UNKNOWN",
                detail="response deliberately discarded after a real commit (test)",
            )
        return result


# ---------------------------------------------------------------------------
class TestRealTransferLedger:
    async def test_contract_is_1_2_0(self, gateway: FabricAdapterGateway) -> None:
        health = await gateway.health()
        assert health.ok and health.contract_version == "1.2.0"

    async def test_vertical_slice_transfer_to_valid_replacement(
        self, factory, gateway, storage
    ) -> None:  # type: ignore[no-untyped-def]
        case = await certified_case(factory, gateway, storage)
        old = await certificate(factory, case["certificate"])
        assert old.pdf_object_key is not None
        old_pdf = await storage.get_object(StorageBucket.CERTIFICATES, old.pdf_object_key)
        t = await approved_transfer(factory, gateway, storage, case)
        # Before the anchor: old SUPERSEDED, no replacement, nothing faked.
        assert (await certificate(factory, old.id)).status == "SUPERSEDED"
        assert (await anchor_of(factory, t.id)).fabric_tx_id is None
        async with factory() as s:
            waiting = await transfers.complete_transfer(s, cfg(), gateway, storage, OFFICER, t.id)
        assert waiting.status == "WAITING_FOR_TRANSFER_ANCHOR"
        # Real commit of AnchorOwnershipTransfer.
        outcome = await deliver_transfer(factory, gateway, t.id)
        assert outcome.status == "ANCHORED", outcome
        anchor = await anchor_of(factory, t.id)
        assert HEX64.match(anchor.fabric_tx_id or "") and anchor.block_number is not None
        on_ledger = await gateway.get_transfer(anchor.anchor_key)
        assert on_ledger is not None and on_ledger.tx_id == anchor.fabric_tx_id
        assert set(on_ledger.raw) == set(TRANSFER_INPUT_FIELDS) | RECORD_META
        assert on_ledger.input_fields(TRANSFER_INPUT_FIELDS) == anchor.ledger_input_dict
        lookup = await gateway.lookup_transaction(anchor.fabric_tx_id or "")
        assert lookup.found and lookup.valid and lookup.block_number == anchor.block_number
        # The ledger records the supersession of the previous certificate.
        prev_on_ledger = await gateway.get_certificate(f"cert:v1:{old.id}")
        assert prev_on_ledger is not None
        assert prev_on_ledger.superseded_by_transfer_key == anchor.anchor_key
        chain = await gateway.ownership_chain(case["parcel"])
        assert [r["transferKey"] for r in chain["transfers"]] == [anchor.anchor_key]
        assert chain["currentOwnershipStateRef"] == t.to_ownership_state_ref
        async with factory() as s:
            report = await transfers.verify_transfer(s, cfg(), gateway, OFFICER, t.id)
        assert report.result == "MATCH" and all(report.checks.values()), report.checks
        # Replacement certificate through the M8 pipeline, on the real ledger.
        async with factory() as s:
            done = await transfers.complete_transfer(
                s, cfg(), gateway, storage, OFFICER, t.id, process_now=True
            )
        assert done.certificate is not None
        if done.status != "ISSUED":
            assert (await deliver_certificate(factory, gateway, done.certificate.id)).status == (
                "ANCHORED"
            )
        new = await certificate(factory, done.certificate.id)
        assert new.status == "ISSUED" and new.transfer_id == t.id
        assert new.supersedes_certificate_id == old.id
        assert (await certificate(factory, old.id)).superseded_by_certificate_id == new.id
        old_view = await public(factory, gateway, storage, old.public_verification_id)
        new_view = await public(factory, gateway, storage, new.public_verification_id)
        assert old_view.result == "SUPERSEDED"
        assert old_view.superseded_by == new.certificate_number
        assert new_view.result == "VALID" and new_view.integrity == "MATCH"
        assert "*" in (new_view.owner_name or "") and "Recipient" not in (new_view.owner_name or "")
        # The superseded artefact is preserved byte-for-byte.
        assert old.pdf_object_key is not None
        again = await storage.get_object(StorageBucket.CERTIFICATES, old.pdf_object_key)
        assert again == old_pdf and bytes_sha256(again) == old.pdf_sha256
        async with factory() as s:
            checked = await public_verification.check_pdf(
                s,
                cfg(),
                gateway,
                storage,
                public_id=old.public_verification_id,
                payload=old_pdf,
                client="127.0.0.1",
            )
        assert checked.result == "MATCH" and checked.certificate_status == "SUPERSEDED"
        async with factory() as s, s.begin():
            new_issue = await cert_repo.find_ledger_event(s, new.id, "ISSUE")
        assert new_issue is not None
        print(
            f"M9 evidence: transfer={t.transfer_ref} transferTx={anchor.fabric_tx_id} "
            f"block={anchor.block_number} payloadSha256={anchor.payload_sha256} "
            f"superseded={old.certificate_number} replacement={new.certificate_number} "
            f"replacementTx={new_issue.fabric_tx_id} replacementBlock={new_issue.block_number}"
        )

    async def test_pr2m2_ownership_rights_follow_the_transfer_and_restrictions_do_not_block(
        self, factory, gateway, storage
    ) -> None:  # type: ignore[no-untyped-def]
        """PR2-M2 scenario 9 on the real ledger: the PR1 transfer closes and opens the PR1
        interests and, in the same transaction, the linked OWNERSHIP rights; a recorded
        restriction on the parcel does not block it (enforcement is PR2-M5)."""
        case = await certified_case(factory, gateway, storage)
        async with factory() as s, s.begin():
            before = (
                await s.execute(
                    text(
                        "SELECT r.id, r.source_ownership_interest_id FROM land_rights r "
                        "WHERE r.parcel_id = CAST(:p AS uuid) AND r.status = 'ACTIVE'"
                    ),
                    {"p": case["parcel"]},
                )
            ).all()
            assert len(before) == 1 and before[0].source_ownership_interest_id is not None
            restriction = (
                await s.execute(
                    text(
                        "INSERT INTO land_rights (parcel_id, right_type_code, effective_from, "
                        "origin, created_by_subject) VALUES (CAST(:p AS uuid), "
                        "'ADMINISTRATIVE_RESTRICTION', current_date, 'RIGHTS_REGISTER', "
                        "'m9-integration-officer') RETURNING id"
                    ),
                    {"p": case["parcel"]},
                )
            ).scalar_one()
            await s.execute(
                text(
                    "INSERT INTO restriction_details (land_right_id, parcel_id, basis, "
                    "source_authority, source_reference, affected_right_id) VALUES "
                    "(:r, CAST(:p AS uuid), 'ADMINISTRATIVE', 'SL-DLRBVP Prototype Registry "
                    "Authority', 'SYN-ORDER-M9', :a)"
                ),
                {"r": restriction, "p": case["parcel"], "a": before[0].id},
            )
        old = await certificate(factory, case["certificate"])
        t = await approved_transfer(factory, gateway, storage, case)
        assert (await deliver_transfer(factory, gateway, t.id)).status == "ANCHORED"
        async with factory() as s:
            done = await transfers.complete_transfer(
                s, cfg(), gateway, storage, OFFICER, t.id, process_now=True
            )
        assert done.certificate is not None
        if done.status != "ISSUED":
            assert (await deliver_certificate(factory, gateway, done.certificate.id)).status == (
                "ANCHORED"
            )
        async with factory() as s, s.begin():
            rows = (
                await s.execute(
                    text(
                        """
                        SELECT r.id, r.status, r.source_ownership_interest_id, r.person_id,
                               r.effective_to, o.is_current, o.person_id AS owner,
                               o.end_date, o.closed_by_transfer_id, o.transfer_id,
                               (SELECT array_agg(e.event_type ORDER BY e.recorded_at)
                                  FROM land_right_events e WHERE e.land_right_id = r.id) AS events
                          FROM land_rights r
                          JOIN ownership_interests o ON o.id = r.source_ownership_interest_id
                         WHERE r.parcel_id = CAST(:p AS uuid)
                        """
                    ),
                    {"p": case["parcel"]},
                )
            ).all()
            still = (
                await s.execute(
                    text("SELECT status FROM land_rights WHERE id = :r"), {"r": restriction}
                )
            ).scalar_one()
        by_interest = {r.source_ownership_interest_id: r for r in rows}
        old_right = by_interest[t.from_interest_id]
        new_right = by_interest[t.to_interest_id]
        assert old_right.status == "ENDED" and not old_right.is_current
        assert old_right.closed_by_transfer_id == t.id
        assert old_right.effective_to == old_right.end_date
        assert old_right.events == ["CREATED", "ENDED"]
        assert new_right.status == "ACTIVE" and new_right.is_current
        assert new_right.transfer_id == t.id and new_right.person_id == new_right.owner
        assert new_right.person_id == UUID(case["recipient"]["person"])
        assert new_right.events == ["CREATED"]
        assert still == "ACTIVE"  # recorded only: not enforced, not ended by the transfer
        async with factory() as s:
            report = await transfers.verify_transfer(s, cfg(), gateway, OFFICER, t.id)
        assert report.result == "MATCH" and all(report.checks.values()), report.checks
        assert (await certificate(factory, old.id)).status == "SUPERSEDED"
        new = await certificate(factory, done.certificate.id)
        assert new.status == "ISSUED" and new.supersedes_certificate_id == old.id
        new_view = await public(factory, gateway, storage, new.public_verification_id)
        assert new_view.result == "VALID" and new_view.integrity == "MATCH"

    async def test_unknown_outcome_reconciled_without_second_write(
        self, factory, gateway, storage
    ) -> None:  # type: ignore[no-untyped-def]
        case = await certified_case(factory, gateway, storage)
        t = await approved_transfer(factory, gateway, storage, case)
        losing = LosingTransferGateway(gateway)
        first = await deliver_transfer(factory, losing, t.id)
        assert first.status == "FAILED_RETRYABLE" and losing.committed is not None
        # PostgreSQL keeps the new owner and records no transaction id it did not see.
        assert (await anchor_of(factory, t.id)).fabric_tx_id is None
        second = await deliver_transfer(factory, gateway, t.id)
        assert second.status == "ANCHORED" and second.detail == "found on ledger"
        anchor = await anchor_of(factory, t.id)
        assert anchor.fabric_tx_id == losing.committed.transaction_id
        found = await gateway.get_transfer(anchor.anchor_key)
        assert found is not None and found.tx_id == anchor.fabric_tx_id
        # Re-submitting the identical transfer is idempotent on the ledger.
        replay = await gateway.submit_transfer(anchor.ledger_input)
        assert replay.outcome == "ALREADY_ANCHORED" and replay.record.tx_id == anchor.fabric_tx_id

    async def test_ledger_refuses_conflicts_and_stale_successors(
        self, factory, gateway, storage
    ) -> None:  # type: ignore[no-untyped-def]
        case = await certified_case(factory, gateway, storage)
        t = await approved_transfer(factory, gateway, storage, case)
        assert (await deliver_transfer(factory, gateway, t.id)).status == "ANCHORED"
        anchor = await anchor_of(factory, t.id)
        genuine = anchor.ledger_input_dict
        # Same key, different content: never overwritten.
        with pytest.raises(GatewayError) as exc:
            await gateway.submit_transfer(json.dumps({**genuine, "payloadHash": "9" * 64}))
        assert exc.value.classification == "ANCHOR_CONFLICT" and not exc.value.retryable
        # A second, different transfer out of the same (already succeeded) state.
        rival = uuid4()
        stale = {
            **genuine,
            "transferKey": f"xfer:v1:{rival}",
            "transferId": str(rival),
            "newOwnershipStateRef": f"osr:v1:{rival}",
            "previousCertificateKey": "",
        }
        with pytest.raises(GatewayError) as exc:
            await gateway.submit_transfer(json.dumps(stale))
        assert exc.value.classification == "ANCHOR_CONFLICT" and not exc.value.retryable
        assert await gateway.get_transfer(f"xfer:v1:{rival}") is None
        found = await gateway.get_transfer(anchor.anchor_key)
        assert found is not None and found.input_fields(TRANSFER_INPUT_FIELDS) == genuine
        async with factory() as s:
            report = await transfers.verify_transfer(s, cfg(), gateway, OFFICER, t.id)
        assert report.result == "MATCH"

    async def test_ledger_privacy(self, factory, gateway, storage) -> None:  # type: ignore[no-untyped-def]
        case = await certified_case(factory, gateway, storage)
        t = await approved_transfer(factory, gateway, storage, case)
        assert (await deliver_transfer(factory, gateway, t.id)).status == "ANCHORED"
        anchor = await anchor_of(factory, t.id)
        record = await gateway.get_transfer(anchor.anchor_key)
        assert record is not None
        dumped = json.dumps(record.raw)
        for who in ("owner", "recipient"):
            for value in case[who].values():
                assert value not in dumped
        assert "Synthetic" not in dumped and "@" not in dumped and "RCP-" not in dumped
        assert "certificates/" not in dumped and t.transfer_ref not in dumped


class TestM7M8RegressionAfterUpgrade:
    async def test_live_registrations_and_certificates_still_verify(
        self, gateway: FabricAdapterGateway, storage: ObjectStorageService
    ) -> None:
        """The LIVE database's anchors (1.0.0/1.1.0) and certificates verify under 1.2.0."""
        engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as s, s.begin():
                parcels = [
                    r[0]
                    for r in await s.execute(
                        text("SELECT parcel_id FROM registration_anchors WHERE status = 'ANCHORED'")
                    )
                ]
                issued = [
                    r[0]
                    for r in await s.execute(
                        text("SELECT id FROM certificates WHERE status = 'ISSUED'")
                    )
                ]
            assert parcels, "the live database has no anchored parcel"
            registration_results = []
            for parcel in parcels:
                async with factory() as s:
                    report = await anchoring.verify_parcel(
                        s, cfg(), gateway, OFFICER, parcel, record_audit=False
                    )
                registration_results.append(report.result)
            certificate_results = []
            for certificate_id in issued:
                async with factory() as s, s.begin():
                    row = await cert_repo.get_certificate(s, certificate_id)
                assert row is not None
                async with factory() as s:
                    v = await certificates.verify_certificate(
                        s, cfg(), gateway, storage, row, principal=OFFICER, record_audit=False
                    )
                certificate_results.append(v.result)
            print(
                f"M7/M8 regression: {len(registration_results)} anchors "
                f"{sorted(set(registration_results))}; {len(certificate_results)} certificates "
                f"{sorted(set(certificate_results))}"
            )
            assert all(r == "MATCH" for r in registration_results), registration_results
            assert all(r == "MATCH" for r in certificate_results), certificate_results
        finally:
            await engine.dispose()

    async def test_m7_and_m8_reads_unchanged(self, gateway: FabricAdapterGateway) -> None:
        anchors, _ = await gateway.list_anchors(100)
        assert anchors and all(a.anchor_id.startswith("reg:v1:") for a in anchors)
        found = await gateway.get_anchor(anchors[0].anchor_id)
        assert found is not None and found.tx_id == anchors[0].tx_id
        records, _ = await gateway.list_certificates(100)
        assert records and all(str(r["certificateKey"]).startswith("cert:v1:") for r in records)
