"""PR1-M8 integration against the REAL development Fabric network and REAL SeaweedFS.

Runs inside the API container on the compose network: certificates are rendered
by WeasyPrint, stored in the private S3 bucket, and committed through the
internal adapter (ADR-0015) to the deployed landregistry chaincode (1.1.0 in
PR1-M8; 1.2.0 since PR1-M9, which keeps the certificate functions unchanged).
Nothing is simulated; the only wrapper (`LosingCertGateway`) forwards to the
real gateway and discards one reply after a real commit.

Also proves the M7 regression after the chaincode upgrade: registration anchors
already on the ledger (the live database's ANCHORED parcels) still verify MATCH.

Skips when the adapter is not reachable. Records are synthetic.
"""

from __future__ import annotations

import asyncio
import io
import json
import re
from collections.abc import AsyncIterator, Iterator
from typing import Any
from uuid import UUID

import httpx
import pypdf
import pytest
from app.blockchain.certificate_canonical import ISSUE_INPUT_FIELDS, REVOKE_INPUT_FIELDS
from app.blockchain.gateway import CertificateSubmitResult, FabricAdapterGateway, GatewayError
from app.core.config import Settings, get_settings
from app.core.security import Principal
from app.db.seed import seed
from app.gis.crs import MeasurementCrs
from app.repositories import anchoring as anchor_repo
from app.repositories import certificates as repo
from app.services import anchoring, certificates, public_verification
from app.services.storage import ObjectStorageService, StorageBucket
from app.services.storage import sha256_hex as bytes_sha256
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import ScratchDatabase, _postgis_reachable, alembic
from tests.db.m7_helpers import register_case

CRS = MeasurementCrs(4326, 32628, -18.0, -12.0)
OFFICER = Principal(
    subject="m8-integration-officer",
    username="m8-integration-officer",
    email=None,
    roles=frozenset({"land_officer"}),
    client_id="m8-integration",
)
ADMIN = Principal(
    subject="m8-integration-admin",
    username="m8-integration-admin",
    email=None,
    roles=frozenset({"national_admin"}),
    client_id="m8-integration",
)
WORKER = "worker:m8-integration"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
RECORD_META = {"docType", "txId", "txTimestamp", "submitterMspId"}
_slot = iter(range(10_000))


def origin() -> tuple[float, float]:
    # A strip used only by this module's scratch database.
    return (round(-13.2700 + next(_slot) * 0.0005, 7), 8.4000)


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
    db = ScratchDatabase("m8f")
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
async def factory(ledger_db: ScratchDatabase) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(ledger_db.url, poolclass=NullPool)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    finally:
        await engine.dispose()


async def anchored_case(factory: async_sessionmaker[AsyncSession], gw: Any) -> dict[str, str]:
    async with factory() as s, s.begin():
        case = await register_case(await s.connection(), origin())
    async with factory() as s:
        await anchoring.request_anchor(s, cfg(), OFFICER, UUID(case["parcel"]))
    async with factory() as s:
        async with s.begin():
            current = await anchor_repo.find_anchor_for_parcel(s, UUID(case["parcel"]))
            assert current is not None
            claimed = await anchor_repo.claim(
                s, worker_id=WORKER, lease_seconds=120, anchor_id=current.id
            )
        assert claimed is not None
        outcome = await anchoring.process_claimed(s, cfg(), gw, claimed, WORKER)
    assert outcome.status == "ANCHORED", outcome
    return case


async def issue(
    factory: Any, gw: Any, storage: ObjectStorageService, parcel: str, key: str
) -> certificates.IssueResult:
    async with factory() as s:
        return await certificates.issue_certificate(
            s, cfg(), gw, storage, OFFICER, UUID(parcel), key=key, process_now=False
        )


async def deliver(
    factory: Any, gw: Any, certificate_id: UUID, kind: str = "ISSUE"
) -> certificates.ProcessOutcome:
    async with factory() as s:
        async with s.begin():
            event = await repo.find_ledger_event(s, certificate_id, kind)
            assert event is not None
            claimed = await repo.claim_ledger_event(
                s, worker_id=WORKER, lease_seconds=120, event_id=event.id
            )
        assert claimed is not None
        return await certificates.process_claimed_event(s, cfg(), gw, claimed, WORKER)


async def row(factory: Any, certificate_id: UUID) -> repo.CertificateRow:
    async with factory() as s, s.begin():
        c = await repo.get_certificate(s, certificate_id)
    assert c is not None
    return c


async def event(factory: Any, certificate_id: UUID, kind: str = "ISSUE") -> repo.LedgerEventRow:
    async with factory() as s, s.begin():
        e = await repo.find_ledger_event(s, certificate_id, kind)
    assert e is not None
    return e


class LosingCertGateway:
    """Forwards to the REAL gateway, then drops one certificate reply after commit."""

    def __init__(self, real: FabricAdapterGateway) -> None:
        self.real = real
        self.channel = real.channel
        self.chaincode = real.chaincode
        self.lose = True
        self.committed: CertificateSubmitResult | None = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self.real, name)

    async def submit_certificate(
        self, function: str, ledger_input_json: str
    ) -> CertificateSubmitResult:
        result = await self.real.submit_certificate(function, ledger_input_json)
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
class TestRealCertificateLedger:
    async def test_contract_is_upgraded(self, gateway: FabricAdapterGateway) -> None:
        health = await gateway.health()
        assert health.ok and health.contract_version == "1.2.0"  # PR1-M9 upgrade

    async def test_vertical_slice_to_public_valid(self, factory, gateway, storage) -> None:  # type: ignore[no-untyped-def]
        case = await anchored_case(factory, gateway)
        result = await issue(factory, gateway, storage, case["parcel"], "m8-int-slice-0001")
        c = result.certificate
        assert c.status == "PENDING_ANCHOR" and c.pdf_object_key is not None
        # The private object exists, is a PDF, and its bytes hash to the recorded SHA-256.
        head = await storage.head_object(StorageBucket.CERTIFICATES, c.pdf_object_key)
        stored = await storage.get_object(StorageBucket.CERTIFICATES, c.pdf_object_key)
        assert head.content_type == "application/pdf" and head.size_bytes == c.pdf_size_bytes
        assert head.user_metadata.get("sha256") == c.pdf_sha256 == bytes_sha256(stored)
        text_ = "".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(stored)).pages)
        assert "PROTOTYPE—NOTALEGALLYBINDINGLANDTITLE" in text_.replace(" ", "").replace("\n", "")
        outcome = await deliver(factory, gateway, c.id)
        assert outcome.status == "ANCHORED", outcome
        issued, e = await row(factory, c.id), await event(factory, c.id)
        assert (
            issued.status == "ISSUED"
            and HEX64.match(e.fabric_tx_id or "")
            and e.block_number is not None
        )
        on_ledger = await gateway.get_certificate(e.ledger_key)
        assert on_ledger is not None and not on_ledger.revoked
        assert on_ledger.issuance.tx_id == e.fabric_tx_id
        assert on_ledger.issuance.raw["pdfSha256"] == c.pdf_sha256 == bytes_sha256(stored)
        assert set(on_ledger.issuance.raw) == set(ISSUE_INPUT_FIELDS) | RECORD_META
        lookup = await gateway.lookup_transaction(e.fabric_tx_id or "")
        assert lookup.found and lookup.valid and lookup.block_number == e.block_number
        async with factory() as s:
            view = await public_verification.verify_public(
                s,
                cfg(),
                gateway,
                storage,
                lookup_type="PUBLIC_REFERENCE",
                value=c.public_verification_id,
                client="127.0.0.1",
            )
        assert (
            view.result == "VALID" and view.integrity == "MATCH" and "*" in (view.owner_name or "")
        )
        async with factory() as s:
            ok = await public_verification.check_pdf(
                s,
                cfg(),
                gateway,
                storage,
                public_id=c.public_verification_id,
                payload=stored,
                client="127.0.0.1",
            )
            bad = await public_verification.check_pdf(
                s,
                cfg(),
                gateway,
                storage,
                public_id=c.public_verification_id,
                payload=stored[:-2] + b"\n\n",
                client="127.0.0.1",
            )
        assert ok.result == "MATCH" and bad.result == "MISMATCH"
        print(
            f"M8 evidence: certificate={c.certificate_number} tx={e.fabric_tx_id} block={e.block_number} "
            f"pdfSha256={c.pdf_sha256}"
        )

    async def test_unknown_outcome_reconciled_without_second_write(
        self, factory, gateway, storage
    ) -> None:  # type: ignore[no-untyped-def]
        case = await anchored_case(factory, gateway)
        c = (await issue(factory, gateway, storage, case["parcel"], "m8-int-lost-0001")).certificate
        losing = LosingCertGateway(gateway)
        first = await deliver(factory, losing, c.id)
        assert first.status == "FAILED_RETRYABLE" and losing.committed is not None
        assert (await row(factory, c.id)).status == "PENDING_ANCHOR"
        second = await deliver(factory, gateway, c.id)
        assert second.status == "ANCHORED" and second.detail == "found on ledger"
        e = await event(factory, c.id)
        assert e.fabric_tx_id == losing.committed.transaction_id
        hist = await gateway.certificate_history(e.ledger_key)
        assert len(hist) == 1 and len(hist[0]["keyHistory"]) == 1
        assert (await row(factory, c.id)).status == "ISSUED"

    async def test_concurrent_issuance_yields_one_certificate(
        self, factory, gateway, storage
    ) -> None:  # type: ignore[no-untyped-def]
        case = await anchored_case(factory, gateway)
        results = await asyncio.gather(
            *(
                issue(factory, gateway, storage, case["parcel"], f"m8-int-race-000{i}")
                for i in range(3)
            )
        )
        assert (
            len({r.certificate.id for r in results}) == 1 and sum(r.created for r in results) == 1
        )
        c = results[0].certificate
        outcomes = await asyncio.gather(deliver(factory, gateway, c.id), return_exceptions=True)
        assert all(not isinstance(o, BaseException) for o in outcomes)
        assert (await row(factory, c.id)).status == "ISSUED"
        async with factory() as s, s.begin():
            assert len(await repo.list_for_parcel(s, UUID(case["parcel"]))) == 1

    async def test_revocation_appends_a_ledger_event(self, factory, gateway, storage) -> None:  # type: ignore[no-untyped-def]
        case = await anchored_case(factory, gateway)
        c = (
            await issue(factory, gateway, storage, case["parcel"], "m8-int-revoke-0001")
        ).certificate
        assert (await deliver(factory, gateway, c.id)).status == "ANCHORED"
        e = await event(factory, c.id)
        issuance_before = (await gateway.get_certificate(e.ledger_key)).issuance.raw  # type: ignore[union-attr]
        async with factory() as s:
            await certificates.revoke_certificate(
                s,
                cfg(),
                gateway,
                ADMIN,
                c.id,
                reason_code="SYNTHETIC_TEST",
                reason="Synthetic M8 integration revocation.",
                key="m8-int-revoke-key",
                process_now=False,
            )
        assert (await deliver(factory, gateway, c.id, "REVOKE")).status == "ANCHORED"
        on_ledger = await gateway.get_certificate(e.ledger_key)
        assert (
            on_ledger is not None
            and on_ledger.revoked
            and on_ledger.issuance.raw == issuance_before
        )
        assert set(on_ledger.revocation.raw) == set(REVOKE_INPUT_FIELDS) | RECORD_META  # type: ignore[union-attr]
        assert "Synthetic M8 integration" not in json.dumps(on_ledger.revocation.raw)  # type: ignore[union-attr]
        hist = await gateway.certificate_history(e.ledger_key)
        assert [h["type"] for h in hist] == ["ISSUANCE", "REVOCATION"]
        async with factory() as s:
            view = await public_verification.verify_public(
                s,
                cfg(),
                gateway,
                storage,
                lookup_type="CERTIFICATE_NUMBER",
                value=c.certificate_number,
                client="127.0.0.1",
            )
        assert view.result == "REVOKED"
        assert c.pdf_object_key is not None
        assert (
            bytes_sha256(await storage.get_object(StorageBucket.CERTIFICATES, c.pdf_object_key))
            == c.pdf_sha256
        )

    async def test_ledger_privacy(self, gateway: FabricAdapterGateway) -> None:
        records, _ = await gateway.list_certificates(100)
        assert records, "expected at least one certificate on the development ledger"
        dumped = json.dumps(records)
        assert "@" not in dumped and "certificates/" not in dumped and "Synthetic" not in dumped
        for record in records:
            assert set(record) == set(ISSUE_INPUT_FIELDS) | RECORD_META


class TestM7RegressionAfterUpgrade:
    async def test_existing_live_registration_anchors_still_verify(
        self, gateway: FabricAdapterGateway
    ) -> None:
        """The LIVE database's ANCHORED parcels (anchored under 1.0.0) verify MATCH under 1.1.0."""
        engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
        try:
            factory = async_sessionmaker(engine, expire_on_commit=False)
            async with factory() as s, s.begin():
                parcels = [
                    r[0]
                    for r in await s.execute(
                        text(
                            "SELECT parcel_id FROM registration_anchors WHERE status = 'ANCHORED' "
                            "AND confirmed_at < (SELECT min(created_at) FROM certificates) "
                            "UNION SELECT parcel_id FROM registration_anchors WHERE status = 'ANCHORED' "
                            "AND NOT EXISTS (SELECT 1 FROM certificates)"
                        )
                    )
                ]
            assert parcels, "the live database has no pre-M8 anchored parcel"
            results = []
            for parcel in parcels:
                async with factory() as s:
                    report = await anchoring.verify_parcel(
                        s, cfg(), gateway, OFFICER, parcel, record_audit=False
                    )
                results.append(report.result)
            print(
                f"M7 regression: {len(results)} pre-upgrade anchors verified: {sorted(set(results))}"
            )
            assert results and all(r == "MATCH" for r in results), results
        finally:
            await engine.dispose()

    async def test_m7_anchor_reads_and_listing_unchanged(
        self, gateway: FabricAdapterGateway
    ) -> None:
        anchors, _ = await gateway.list_anchors(100)
        assert anchors and all(a.anchor_id.startswith("reg:v1:") for a in anchors)
        found = await gateway.get_anchor(anchors[0].anchor_id)
        assert found is not None and found.tx_id == anchors[0].tx_id
