"""PR1-M9 ownership transfer: eligibility, atomic approval, history preservation,
certificate supersession, ledger anchoring, recovery, verification, the
replacement certificate, database guards and migration policy.

Real PostGIS and the real WeasyPrint renderer throughout. The ledger is the
TEST-ONLY `FakeTransferLedger` (chaincode 1.2.0 semantics) and storage is in
memory, so failure modes can be scripted. The same flows against the real
Fabric network are in tests/integration/test_m9_fabric_transfers.py.
"""

from __future__ import annotations

import asyncio
import io
import json
from collections.abc import AsyncIterator, Iterator
from typing import Any
from uuid import UUID, uuid4

import pypdf
import pytest
from app.blockchain.transfer_canonical import TRANSFER_INPUT_FIELDS
from app.core.config import Settings, get_settings
from app.core.security import Principal
from app.db.schema import EXPECTED_SCHEMA_REVISION
from app.db.seed import seed
from app.repositories import certificates as cert_repo
from app.repositories import transfers as repo
from app.services import anchoring, certificates, public_verification, transfers
from app.services.storage import sha256_hex as bytes_sha256
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import (
    ScratchDatabase,
    alembic,
    expect_db_error,
    pre_pr2_audit_schema,
    sqlstate,
)
from tests.db.m7_helpers import FakeLedger, register_case
from tests.db.m8_helpers import MemoryStorage
from tests.db.m9_helpers import FakeTransferLedger, add_citizen, link_owner
from tests.db.test_m7_anchoring import CRS, attempt, next_origin, snapshot

Factory = async_sessionmaker[AsyncSession]


def principal(subject: str, role: str) -> Principal:
    return Principal(
        subject=subject,
        username=subject,
        email=None,
        roles=frozenset({role}),
        client_id="m9-test",
        full_name="Synthetic M9 Citizen",
    )


OFFICER = principal("m9-officer", "land_officer")
OFFICER_2 = principal("m9-officer-2", "land_officer")
WORKER = "worker:m9-test"


def citizen(subject: str) -> Principal:
    return principal(subject, "citizen")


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
def m9_db(postgis_available: None) -> Iterator[ScratchDatabase]:
    db = ScratchDatabase("m9")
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
async def factory(m9_db: ScratchDatabase) -> AsyncIterator[Factory]:
    transfers.recipient_limiter.reset()
    engine = create_async_engine(m9_db.url, poolclass=NullPool)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------
async def deliver_certificate(
    factory: Factory, ledger: FakeLedger, certificate_id: UUID
) -> certificates.ProcessOutcome | None:
    async with factory() as s:
        async with s.begin():
            event = await cert_repo.find_ledger_event(s, certificate_id, "ISSUE")
            assert event is not None
            claimed = await cert_repo.claim_ledger_event(
                s, worker_id=WORKER, lease_seconds=120, event_id=event.id
            )
        if claimed is None:
            return None
        return await certificates.process_claimed_event(s, cfg(), ledger, claimed, WORKER)


async def issued_case(
    factory: Factory,
    ledger: FakeTransferLedger,
    storage: MemoryStorage,
    *,
    with_certificate: bool = True,
) -> dict[str, Any]:
    """A REGISTERED, ANCHORED parcel (optionally with an ISSUED certificate), its owner
    (with a citizen profile), an intended recipient and an unrelated citizen."""
    tag = uuid4().hex[:8]
    async with factory() as s, s.begin():
        conn = await s.connection()
        reg = await register_case(conn, next_origin())
        owner = await link_owner(conn, reg["app"], f"m9-owner-{tag}")
        recipient = await add_citizen(conn, f"m9-recipient-{tag}", "Synthetic Recipient Ibrahim")
        other = await add_citizen(conn, f"m9-other-{tag}", "Synthetic Other Citizen")
    await snapshot(factory, reg["parcel"])
    outcome = await attempt(factory, ledger, reg["parcel"])
    assert outcome is not None and outcome.status == "ANCHORED"
    case: dict[str, Any] = {
        "reg": reg,
        "parcel": reg["parcel"],
        "owner": owner,
        "recipient": recipient,
        "other": other,
    }
    if with_certificate:
        async with factory() as s:
            result = await certificates.issue_certificate(
                s,
                cfg(),
                ledger,
                storage,
                OFFICER,
                UUID(reg["parcel"]),
                key=f"iss-{tag}",
                process_now=False,
            )
        await deliver_certificate(factory, ledger, result.certificate.id)
        case["certificate"] = result.certificate.id
    return case


async def state_ref(factory: Factory, parcel: str) -> str:
    async with factory() as s, s.begin():
        ownership = await repo.parcel_ownership(s, UUID(parcel))
    assert ownership is not None and ownership.current_state_ref is not None
    return ownership.current_state_ref


async def request(
    factory: Factory,
    case: dict[str, Any],
    *,
    owner: dict[str, str] | None = None,
    recipient_code: str | None = None,
    expected: str | None = None,
    key: str | None = None,
    notes: str | None = "Synthetic prototype transfer.",
) -> transfers.RequestResult:
    who = owner or case["owner"]
    expected_ref = expected or await state_ref(factory, case["parcel"])
    async with factory() as s:
        return await transfers.request_transfer(
            s,
            cfg(),
            citizen(who["subject"]),
            parcel_id=UUID(case["parcel"]),
            recipient_code=recipient_code or case["recipient"]["code"],
            expected_ownership_state_ref=expected_ref,
            notes=notes,
            key=key or f"req-{uuid4().hex}",
        )


async def under_review(factory: Factory, transfer: repo.TransferRow) -> repo.TransferRow:
    async with factory() as s:
        return await transfers.start_review(
            s, OFFICER, transfer.id, expected_version=transfer.version
        )


async def approve(
    factory: Factory,
    ledger: FakeTransferLedger,
    storage: MemoryStorage,
    transfer: repo.TransferRow,
    *,
    who: Principal = OFFICER,
    key: str | None = None,
) -> transfers.DecisionResult:
    async with factory() as s:
        return await transfers.approve_transfer(
            s,
            cfg(),
            ledger,
            storage,
            who,
            transfer.id,
            expected_version=transfer.version,
            approval_note="Synthetic approval.",
            internal_note=None,
            key=key or f"apr-{uuid4().hex}",
            process_now=False,
        )


async def approved_case(
    factory: Factory, ledger: FakeTransferLedger, storage: MemoryStorage, **kw: Any
) -> tuple[dict[str, Any], repo.TransferRow]:
    case = await issued_case(factory, ledger, storage, **kw)
    t = await under_review(factory, (await request(factory, case)).transfer)
    return case, (await approve(factory, ledger, storage, t)).transfer


async def deliver_transfer(
    factory: Factory, ledger: FakeTransferLedger, transfer_id: UUID, worker: str = WORKER
) -> transfers.ProcessOutcome | None:
    async with factory() as s:
        async with s.begin():
            anchor = await repo.find_anchor(s, transfer_id)
            assert anchor is not None
            claimed = await repo.claim_anchor(
                s, worker_id=worker, lease_seconds=120, anchor_id=anchor.id
            )
        if claimed is None:
            return None
        return await transfers.process_claimed_anchor(s, cfg(), ledger, claimed, worker)


async def complete(
    factory: Factory, ledger: FakeTransferLedger, storage: MemoryStorage, transfer_id: UUID
) -> transfers.CompletionResult:
    async with factory() as s:
        return await transfers.complete_transfer(
            s, cfg(), ledger, storage, anchoring.SYSTEM_WORKER, transfer_id
        )


async def verify(factory: Factory, ledger: FakeTransferLedger, transfer_id: UUID):  # type: ignore[no-untyped-def]
    async with factory() as s:
        return await transfers.verify_transfer(s, cfg(), ledger, OFFICER, transfer_id)


async def rows(factory: Factory, sql: str, params: dict[str, Any]) -> list[Any]:
    async with factory() as s, s.begin():
        return list((await s.execute(text(sql), params)).all())


async def interests(factory: Factory, parcel: str) -> list[Any]:
    return await rows(
        factory,
        "SELECT id, person_id, interest_type, share_numerator, share_denominator, start_date, "
        "end_date, is_current, source_event, registration_decision_id, transfer_id, "
        "closed_by_transfer_id, end_reason, created_at, created_by_subject "
        "FROM ownership_interests WHERE parcel_id = CAST(:p AS uuid) ORDER BY created_at, id",
        {"p": parcel},
    )


async def certificate(factory: Factory, certificate_id: UUID) -> cert_repo.CertificateRow:
    async with factory() as s, s.begin():
        row = await cert_repo.get_certificate(s, certificate_id)
    assert row is not None
    return row


async def event_types(factory: Factory, transfer_id: UUID) -> list[str]:
    async with factory() as s, s.begin():
        return [e.event_type for e in await repo.list_events(s, transfer_id)]


async def cert_history(factory: Factory, certificate_id: UUID) -> list[str]:
    async with factory() as s, s.begin():
        return [h.event_type for h in await cert_repo.list_history(s, certificate_id)]


COUNT_SQL = {
    "interests": "SELECT count(*) FROM ownership_interests WHERE parcel_id = CAST(:p AS uuid)",
    "current": "SELECT count(*) FROM ownership_interests "
    "WHERE parcel_id = CAST(:p AS uuid) AND is_current",
    "history": "SELECT count(*) FROM ownership_history WHERE parcel_id = CAST(:p AS uuid)",
    "anchors": "SELECT count(*) FROM transfer_anchors WHERE parcel_id = CAST(:p AS uuid)",
    "certificates": "SELECT count(*) FROM certificates WHERE parcel_id = CAST(:p AS uuid)",
    "superseded": "SELECT count(*) FROM certificates "
    "WHERE parcel_id = CAST(:p AS uuid) AND status = 'SUPERSEDED'",
}


async def counts(factory: Factory, parcel: str) -> dict[str, int]:
    return {
        name: (await rows(factory, sql, {"p": parcel}))[0][0] for name, sql in COUNT_SQL.items()
    }


async def cancel(
    factory: Factory, case: dict[str, Any], t: repo.TransferRow, who: dict[str, str] | None = None
) -> repo.TransferRow:
    async with factory() as s:
        return await transfers.cancel_transfer(
            s, citizen((who or case["owner"])["subject"]), t.id, expected_version=t.version
        )


async def public_result(
    factory: Factory, ledger: FakeTransferLedger, storage: MemoryStorage, public_id: str
) -> public_verification.PublicCertificateView:
    async with factory() as s:
        return await public_verification.verify_public(
            s,
            cfg(),
            ledger,
            storage,
            lookup_type="PUBLIC_REFERENCE",
            value=public_id,
            client="127.0.0.1",
        )


# ---------------------------------------------------------------------------
# Request: eligibility, BOLA, staleness, duplicates, idempotency, no side effects
# ---------------------------------------------------------------------------
class TestRequest:
    async def test_request_has_no_side_effects(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        before = (await counts(factory, case["parcel"]), await interests(factory, case["parcel"]))
        expected = await state_ref(factory, case["parcel"])
        result = await request(factory, case, expected=expected)
        t = result.transfer
        assert result.created and t.status == "SUBMITTED" and t.version == 1
        assert expected == f"osr:v1:{case['reg']['decision']}" == t.expected_ownership_state_ref
        assert t.to_ownership_state_ref == f"osr:v1:{t.id}"
        assert t.interest_type == "FREEHOLD_SOLE"
        assert (t.share_numerator, t.share_denominator) == (1, 1)
        request_doc = json.loads(t.request_canonical)
        assert request_doc["requestSchema"] == "sl-dlrbvp/transfer-request/v1"
        assert request_doc["toRecipientRef"] == case["recipient"]["code"]
        assert "Synthetic Recipient" not in t.request_canonical
        # Submitting changes no ownership, certificate or ledger state (#48).
        after = (await counts(factory, case["parcel"]), await interests(factory, case["parcel"]))
        assert after == before
        assert (await certificate(factory, case["certificate"])).status == "ISSUED"
        assert ledger.transfer_submit_calls == 0
        assert await event_types(factory, t.id) == ["SUBMITTED"]

    async def test_only_the_current_owner_may_request(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        for who in (case["other"], case["recipient"]):
            with pytest.raises(transfers.TransferError) as exc:
                await request(factory, case, owner=who, recipient_code=case["owner"]["code"])
            assert exc.value.code == "transfer_not_current_owner"
            assert exc.value.http_status == 403
        with pytest.raises(transfers.TransferError) as exc:
            await request(factory, case, owner={"subject": "m9-no-profile"})
        assert exc.value.code == "transfer_not_current_owner"
        denied = await rows(
            factory,
            "SELECT outcome FROM audit_events WHERE action = 'TRANSFER_REQUESTED' "
            "AND actor_subject = :s",
            {"s": case["other"]["subject"]},
        )
        assert [r.outcome for r in denied] == ["DENIED"]

    async def test_stale_expected_state_is_refused(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        with pytest.raises(transfers.TransferError) as exc:
            await request(factory, case, expected=f"osr:v1:{uuid4()}")
        assert exc.value.code == "transfer_stale" and exc.value.http_status == 409

    async def test_recipient_must_resolve_and_differ_from_the_owner(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        for code, expected_code in (
            ("RCP-0000-0000-0000", "recipient_not_found"),
            ("not a code", "recipient_not_found"),
            (case["owner"]["code"], "recipient_is_owner"),
        ):
            with pytest.raises(transfers.TransferError) as exc:
                await request(factory, case, recipient_code=code)
            assert exc.value.code == expected_code, code
        async with factory() as s:
            preview = await transfers.resolve_recipient(
                s, citizen(case["owner"]["subject"]), case["recipient"]["code"].lower()
            )
        # Only a masked name: no contact details, no identifiers.
        assert preview.recipient_code == case["recipient"]["code"]
        assert preview.masked_name == "S******** R******** I******"

    async def test_recipient_lookups_are_rate_limited(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage, with_certificate=False)
        transfers.recipient_limiter.reset()
        owner = citizen(case["owner"]["subject"])
        async with factory() as s:
            for _ in range(transfers.RECIPIENT_LOOKUPS_PER_MINUTE):
                with pytest.raises(transfers.TransferError):
                    await transfers.resolve_recipient(s, owner, "RCP-ZZZZ-ZZZZ-ZZZZ")
            with pytest.raises(transfers.TransferError) as exc:
                await transfers.resolve_recipient(s, owner, case["recipient"]["code"])
        assert exc.value.code == "rate_limited" and exc.value.http_status == 429
        transfers.recipient_limiter.reset()

    async def test_one_active_transfer_per_parcel(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        first = (await request(factory, case)).transfer
        with pytest.raises(transfers.TransferError) as exc:
            await request(factory, case, recipient_code=case["other"]["code"])
        assert exc.value.code == "transfer_already_pending"
        assert (await cancel(factory, case, first)).status == "CANCELLED"
        # Two concurrent requests against the same ownership state: exactly one exists.
        results = await asyncio.gather(
            request(factory, case),
            request(factory, case, recipient_code=case["other"]["code"]),
            return_exceptions=True,
        )
        created = [r for r in results if isinstance(r, transfers.RequestResult)]
        refused = [r for r in results if isinstance(r, transfers.TransferError)]
        assert len(created) == 1 and len(refused) == 1, results
        assert refused[0].code in ("transfer_already_pending", "transfer_request_in_progress")
        async with factory() as s, s.begin():
            exc2 = await expect_db_error(
                await s.connection(),
                "UPDATE ownership_transfers SET status = 'SUBMITTED' WHERE id = CAST(:t AS uuid)",
                {"t": str(first.id)},
            )
        assert sqlstate(exc2) == "55000"  # CANCELLED is final
        assert (await counts(factory, case["parcel"]))["current"] == 1

    async def test_idempotent_replay_and_key_reuse(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        first = await request(factory, case, key="m9-replay-key-0001")
        again = await request(factory, case, key="m9-replay-key-0001")
        assert again.replayed and again.transfer.id == first.transfer.id
        with pytest.raises(transfers.TransferError) as exc:
            await request(factory, case, key="m9-replay-key-0001", notes="Different notes.")
        assert exc.value.code == "idempotency_key_reused"

    async def test_known_integrity_problems_block_the_request(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        async with factory() as s, s.begin():
            conn = await s.connection()
            reg = await register_case(conn, next_origin())
            owner = await link_owner(conn, reg["app"], f"m9-owner-{uuid4().hex[:8]}")
            recipient = await add_citizen(conn, f"m9-r-{uuid4().hex[:8]}", "Synthetic R")
        unanchored = {"reg": reg, "parcel": reg["parcel"], "owner": owner, "recipient": recipient}
        with pytest.raises(transfers.TransferError) as exc:
            await request(factory, unanchored)
        assert "registration_not_anchored" in exc.value.details["problems"]
        # Anchored, then the authoritative registration is tampered: a known MISMATCH.
        case = await issued_case(factory, ledger, storage)
        async with factory() as s, s.begin():
            await s.execute(
                text("UPDATE parcels SET land_use = 'COMMERCIAL' WHERE id = CAST(:p AS uuid)"),
                {"p": case["parcel"]},
            )
        with pytest.raises(transfers.TransferError) as exc:
            await request(factory, case)
        assert "registration_integrity_mismatch" in exc.value.details["problems"]

    async def test_certificate_in_progress_blocks_the_request(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage, with_certificate=False)
        async with factory() as s:
            await certificates.issue_certificate(
                s,
                cfg(),
                ledger,
                storage,
                OFFICER,
                UUID(case["parcel"]),
                key="m9-pending-cert",
                process_now=False,
            )  # PENDING_ANCHOR
        with pytest.raises(transfers.TransferError) as exc:
            await request(factory, case)
        assert "certificate_issuance_in_progress" in exc.value.details["problems"]


# ---------------------------------------------------------------------------
# Review, rejection, cancellation
# ---------------------------------------------------------------------------
class TestReviewDecisions:
    async def test_rejection_changes_nothing_but_the_transfer(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        t = await under_review(factory, (await request(factory, case)).transfer)
        before = (await counts(factory, case["parcel"]), await interests(factory, case["parcel"]))
        async with factory() as s:
            with pytest.raises(transfers.TransferError) as exc:
                await transfers.reject_transfer(
                    s,
                    OFFICER,
                    t.id,
                    expected_version=t.version,
                    reason=" ",
                    internal_note=None,
                    key="m9-reject-0",
                )
        assert exc.value.code == "reason_required"
        async with factory() as s:
            result = await transfers.reject_transfer(
                s,
                OFFICER,
                t.id,
                expected_version=t.version,
                reason="Synthetic: evidence of consent is missing.",
                internal_note="internal",
                key="m9-reject-1",
            )
        assert result.transfer.status == "REJECTED" and result.decision.decision == "REJECTED"
        after = (await counts(factory, case["parcel"]), await interests(factory, case["parcel"]))
        assert after == before
        assert (await certificate(factory, case["certificate"])).status == "ISSUED"
        assert ledger.transfer_submit_calls == 0
        # Ownership stays with the original owner, who may request again.
        assert (await request(factory, case)).created

    async def test_cancel_only_before_review_and_only_by_the_requester(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        t = (await request(factory, case)).transfer
        with pytest.raises(transfers.TransferError) as exc:
            await cancel(factory, case, t, who=case["other"])
        assert exc.value.code == "transfer_not_found"  # BOLA: not even confirmed to exist
        reviewed = await under_review(factory, t)
        with pytest.raises(transfers.TransferError) as exc:
            await cancel(factory, case, reviewed)
        assert exc.value.code == "transfer_not_cancellable"

    async def test_parties_cannot_decide(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        t = (await request(factory, case)).transfer
        for subject in (case["owner"]["subject"], case["recipient"]["subject"]):
            async with factory() as s:
                with pytest.raises(transfers.TransferError) as exc:
                    await transfers.start_review(
                        s, principal(subject, "land_officer"), t.id, expected_version=t.version
                    )
            assert exc.value.code == "officer_forbidden"


async def audit_actions(factory: Factory, resource_id: UUID | str) -> list[str]:
    found = await rows(
        factory,
        "SELECT action FROM audit_events WHERE resource_id = CAST(:r AS uuid) "
        "AND outcome = 'SUCCESS' ORDER BY occurred_at, id",
        {"r": str(resource_id)},
    )
    return [r.action for r in found]


# ---------------------------------------------------------------------------
# Approval: atomic, history-preserving, concurrency-safe, stale-safe
# ---------------------------------------------------------------------------
class TestApproval:
    async def test_approval_is_atomic_and_preserves_history(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        old_cert = await certificate(factory, case["certificate"])
        before = await interests(factory, case["parcel"])
        assert len(before) == 1
        t = await under_review(factory, (await request(factory, case)).transfer)
        result = await approve(factory, ledger, storage, t)
        approved = result.transfer
        assert not result.replayed and approved.status == "APPROVED"
        assert result.decision.decision == "APPROVED"
        assert result.decision.registration_check == "MATCH"
        after = await interests(factory, case["parcel"])
        assert len(after) == 2
        old, new = (
            next(i for i in after if i.id == before[0].id),
            next(i for i in after if i.id != before[0].id),
        )
        # The previous ownership is closed, never overwritten: every original fact stays.
        for field in (
            "person_id",
            "interest_type",
            "share_numerator",
            "share_denominator",
            "start_date",
            "source_event",
            "registration_decision_id",
            "created_at",
        ):
            assert getattr(old, field) == getattr(before[0], field), field
        assert not old.is_current and old.end_date == approved.effective_date
        assert old.closed_by_transfer_id == approved.id and old.end_reason == "TRANSFER"
        # The new ownership is a new row, whole share, sourced from this transfer.
        assert new.is_current and new.transfer_id == approved.id
        assert str(new.person_id) == case["recipient"]["person"]
        assert (new.share_numerator, new.share_denominator) == (1, 1)
        assert new.source_event == "TRANSFER" and new.registration_decision_id is None
        assert approved.to_interest_id == new.id
        history = await rows(
            factory,
            "SELECT event_type FROM ownership_history WHERE parcel_id = CAST(:p AS uuid) "
            "ORDER BY recorded_at, id",
            {"p": case["parcel"]},
        )
        assert [h.event_type for h in history] == [
            "INTEREST_OPENED",
            "INTEREST_CLOSED",
            "INTEREST_OPENED",
        ]
        # The previous certificate is SUPERSEDED (artefact and snapshot untouched); no
        # successor yet, so the public view names none.
        superseded = await certificate(factory, case["certificate"])
        assert superseded.status == "SUPERSEDED" and superseded.superseded_by_certificate_id is None
        assert approved.superseded_certificate_id == old_cert.id
        assert superseded.pdf_sha256 == old_cert.pdf_sha256
        assert superseded.snapshot_sha256 == old_cert.snapshot_sha256
        view = await public_result(factory, ledger, storage, old_cert.public_verification_id)
        assert view.result == "SUPERSEDED" and view.superseded_by is None
        assert "SUPERSEDED" in await cert_history(factory, old_cert.id)
        # Anchoring is asynchronous: a PENDING transfer anchor, nothing on the ledger yet.
        async with factory() as s, s.begin():
            anchor = await repo.find_anchor(s, approved.id)
        assert anchor is not None and anchor.status == "PENDING"
        assert anchor.anchor_key == f"xfer:v1:{approved.id}"
        assert ledger.transfer_submit_calls == 0
        assert await event_types(factory, approved.id) == [
            "SUBMITTED",
            "REVIEW_STARTED",
            "APPROVED",
            "PREVIOUS_OWNERSHIP_CLOSED",
            "NEW_OWNERSHIP_CREATED",
            "CERTIFICATE_SUPERSEDED",
            "ANCHOR_REQUESTED",
        ]
        actions = await audit_actions(factory, approved.id)
        assert {"TRANSFER_APPROVED", "TRANSFER_ANCHOR_REQUESTED"} <= set(actions)
        assert "OWNERSHIP_CLOSED" in await audit_actions(factory, old.id)
        assert "OWNERSHIP_CREATED" in await audit_actions(factory, new.id)
        assert "CERTIFICATE_SUPERSEDED" in await audit_actions(factory, old_cert.id)

    async def test_concurrent_approvals_produce_one_transfer(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        t = await under_review(factory, (await request(factory, case)).transfer)
        keys = ("m9-race-a-" + uuid4().hex, "m9-race-b-" + uuid4().hex)
        results = await asyncio.gather(
            approve(factory, ledger, storage, t, who=OFFICER, key=keys[0]),
            approve(factory, ledger, storage, t, who=OFFICER_2, key=keys[1]),
            return_exceptions=True,
        )
        won = [i for i, r in enumerate(results) if isinstance(r, transfers.DecisionResult)]
        lost = [r for r in results if isinstance(r, transfers.TransferError)]
        assert len(won) == 1 and len(lost) == 1, results
        assert lost[0].code in ("transfer_already_decided", "transfer_version_conflict")
        c = await counts(factory, case["parcel"])
        assert (c["interests"], c["current"], c["anchors"], c["superseded"]) == (2, 1, 1, 1)
        decisions = await rows(
            factory,
            "SELECT count(*) FROM ownership_transfer_decisions WHERE transfer_id = CAST(:t AS uuid)",
            {"t": str(t.id)},
        )
        assert decisions[0][0] == 1
        # The winner's retry with the same key is a replay, not a second approval.
        winner = OFFICER if won[0] == 0 else OFFICER_2
        replay = await approve(factory, ledger, storage, t, who=winner, key=keys[won[0]])
        assert replay.replayed and replay.transfer.status == "APPROVED"
        assert (await counts(factory, case["parcel"])) == c

    async def test_stale_ownership_is_refused_without_side_effects(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        t = await under_review(factory, (await request(factory, case)).transfer)
        # The ownership changes underneath the request (a synthetic correction).
        async with factory() as s, s.begin():
            await s.execute(
                text(
                    "UPDATE ownership_interests SET is_current = false, end_date = CURRENT_DATE, "
                    "end_reason = 'CORRECTION', closed_by_subject = 'm9-test' "
                    "WHERE id = CAST(:i AS uuid)"
                ),
                {"i": str(t.from_interest_id)},
            )
        before = await counts(factory, case["parcel"])
        with pytest.raises(transfers.TransferError) as exc:
            await approve(factory, ledger, storage, t)
        assert exc.value.code == "transfer_stale"
        assert (await counts(factory, case["parcel"])) == before
        async with factory() as s, s.begin():
            unchanged = await repo.get_transfer(s, t.id)
            assert await repo.find_decision(s, t.id) is None
        assert unchanged is not None and unchanged.status == "UNDER_REVIEW"
        assert (await certificate(factory, case["certificate"])).status == "ISSUED"

    async def test_known_ledger_mismatch_blocks_but_unavailability_does_not(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        t = await under_review(factory, (await request(factory, case)).transfer)
        anchor = next(a for a in ledger.anchors.values() if a["parcelId"] == case["parcel"])
        genuine = anchor["payloadHash"]
        anchor["payloadHash"] = "0" * 64
        before = await counts(factory, case["parcel"])
        with pytest.raises(transfers.TransferError) as exc:
            await approve(factory, ledger, storage, t)
        assert exc.value.code == "transfer_integrity_mismatch"
        assert exc.value.details["registrationCheck"] == "MISMATCH"
        assert (await counts(factory, case["parcel"])) == before
        # Unavailable is not invalid: the approval proceeds and records the check result.
        anchor["payloadHash"] = genuine
        ledger.get_failures.append(FakeLedger.unavailable())
        result = await approve(factory, ledger, storage, t)
        assert result.transfer.status == "APPROVED"
        assert result.decision.registration_check == "LEDGER_UNAVAILABLE"

    async def test_previous_owner_refused_new_owner_eligible(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case, first = await approved_case(factory, ledger, storage)
        # The previous owner can no longer transfer (#58).
        with pytest.raises(transfers.TransferError) as exc:
            await request(factory, case, recipient_code=case["other"]["code"])
        assert exc.value.code == "transfer_not_current_owner"
        new_owner = case["recipient"]
        expected = await state_ref(factory, case["parcel"])
        assert expected == f"osr:v1:{first.id}" == first.to_ownership_state_ref
        # The new owner may transfer once the previous transfer is anchored (#59).
        onward = {**case, "owner": new_owner}
        with pytest.raises(transfers.TransferError) as exc:
            await request(factory, onward, recipient_code=case["other"]["code"])
        assert "previous_transfer_not_anchored" in exc.value.details["problems"]
        delivered = await deliver_transfer(factory, ledger, first.id)
        assert delivered is not None and delivered.status == "ANCHORED"
        second = (await request(factory, onward, recipient_code=case["other"]["code"])).transfer
        assert second.expected_ownership_state_ref == f"osr:v1:{first.id}"
        reviewed = await under_review(factory, second)
        decided = await approve(factory, ledger, storage, reviewed)
        assert decided.decision.previous_transfer_check == "MATCH"
        assert (await deliver_transfer(factory, ledger, second.id)).status == "ANCHORED"  # type: ignore[union-attr]
        async with factory() as s, s.begin():
            held = {
                who: [h.parcel_id for h in await repo.holdings_for_subject(s, case[who]["subject"])]
                for who in ("owner", "recipient", "other")
            }
            chronology = await repo.ownership_chronology(s, UUID(case["parcel"]))
        assert held == {"owner": [], "recipient": [], "other": [UUID(case["parcel"])]}
        assert [str(i.person_id) for i in chronology] == [
            case["owner"]["person"],
            case["recipient"]["person"],
            case["other"]["person"],
        ]
        assert [i.is_current for i in chronology] == [False, False, True]
        chain = await ledger.ownership_chain(case["parcel"])
        assert [r["transferKey"] for r in chain["transfers"]] == [
            f"xfer:v1:{first.id}",
            f"xfer:v1:{second.id}",
        ]


async def anchor_of(factory: Factory, transfer_id: UUID) -> repo.TransferAnchorRow:
    async with factory() as s, s.begin():
        anchor = await repo.find_anchor(s, transfer_id)
    assert anchor is not None
    return anchor


async def attempts_of(factory: Factory, anchor_id: UUID) -> list[tuple[int, str, str | None]]:
    async with factory() as s, s.begin():
        found = await repo.list_attempts(s, anchor_id)
    return [(a.attempt_no, a.operation, a.outcome) for a in found]


# ---------------------------------------------------------------------------
# Ledger anchoring: hash-only, idempotent, recoverable, conflict-safe
# ---------------------------------------------------------------------------
class TestAnchoring:
    async def test_anchor_is_hash_only_and_verifies(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case, t = await approved_case(factory, ledger, storage)
        outcome = await deliver_transfer(factory, ledger, t.id)
        assert outcome is not None and outcome.status == "ANCHORED"
        anchor = await anchor_of(factory, t.id)
        record = ledger.transfers[anchor.anchor_key]
        assert anchor.status == "ANCHORED" and anchor.fabric_tx_id == record["txId"]
        assert anchor.block_number is not None
        assert {k: record[k] for k in TRANSFER_INPUT_FIELDS} == anchor.ledger_input_dict
        assert (
            record["payloadHash"]
            == anchor.payload_sha256
            == bytes_sha256(anchor.canonical_payload.encode())
        )
        assert record["previousCertificateKey"] == f"cert:v1:{case['certificate']}"
        # No personal data on the ledger (#67): no names, persons, subjects or codes.
        dumped = ledger.dump()
        for who in ("owner", "recipient", "other"):
            for value in case[who].values():
                assert value not in dumped, value
        for name in ("Synthetic Recipient", "Synthetic Other", "Synthetic M9"):
            assert name not in dumped
        assert (await verify(factory, ledger, t.id)).result == "MATCH"
        async with factory() as s:
            registration = await anchoring.verify_parcel(
                s, cfg(), ledger, OFFICER, UUID(case["parcel"]), record_audit=False
            )
        assert registration.result == "MATCH"  # the M7 registration anchor is unaffected
        assert "ANCHORED" in await event_types(factory, t.id)
        assert "TRANSFER_ANCHORED" in await audit_actions(factory, t.id)

    async def test_lost_response_is_reconciled_not_resubmitted(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        _, t = await approved_case(factory, ledger, storage)
        ledger.lose_next_transfer_response = True
        first = await deliver_transfer(factory, ledger, t.id)
        assert first is not None and first.status == "FAILED_RETRYABLE"
        assert ledger.transfer_write_count == 1
        second = await deliver_transfer(factory, ledger, t.id)
        assert second is not None and (second.status, second.detail) == (
            "ANCHORED",
            "found on ledger",
        )
        assert ledger.transfer_submit_calls == 1 and ledger.transfer_write_count == 1
        anchor = await anchor_of(factory, t.id)
        assert await attempts_of(factory, anchor.id) == [
            (1, "RECONCILE", "NOT_ON_LEDGER"),
            (1, "SUBMIT", "FAILED"),
            (2, "RECONCILE", "FOUND_ON_LEDGER"),
        ]
        replay = await ledger.submit_transfer(anchor.ledger_input)
        assert replay.outcome == "ALREADY_ANCHORED" and ledger.transfer_write_count == 1

    async def test_crash_after_submit_is_recovered_by_the_next_worker(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        _, t = await approved_case(factory, ledger, storage)
        anchor = await anchor_of(factory, t.id)
        # A worker leased the anchor, recorded its SUBMIT intent, submitted, and died.
        async with factory() as s, s.begin():
            claimed = await repo.claim_anchor(
                s, worker_id="worker:dead", lease_seconds=0.5, anchor_id=anchor.id
            )
            assert claimed is not None
            assert await repo.update_anchor(
                s, anchor.id, "worker:dead", status="SUBMITTED", attempt_count=1
            )
            await repo.insert_attempt(
                s,
                anchor=claimed,
                attempt_no=1,
                operation="SUBMIT",
                function="AnchorOwnershipTransfer",
                worker_id="worker:dead",
                correlation_id=None,
            )
        await ledger.submit_transfer(anchor.ledger_input)
        submits = ledger.transfer_submit_calls
        await asyncio.sleep(0.8)  # the dead worker's lease expires
        outcome = await deliver_transfer(factory, ledger, t.id, worker="worker:rescuer")
        assert outcome is not None and outcome.status == "ANCHORED"
        assert ledger.transfer_submit_calls == submits and ledger.transfer_write_count == 1
        assert await attempts_of(factory, anchor.id) == [
            (1, "SUBMIT", "ABANDONED"),
            (2, "RECONCILE", "FOUND_ON_LEDGER"),
        ]

    async def test_concurrent_workers_write_once(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        _, t = await approved_case(factory, ledger, storage)
        outcomes = await asyncio.gather(
            *(deliver_transfer(factory, ledger, t.id, worker=f"worker:{n}") for n in range(4))
        )
        delivered = [o for o in outcomes if o is not None]
        assert [o.status for o in delivered] == ["ANCHORED"]
        assert ledger.transfer_write_count == 1
        assert (await anchor_of(factory, t.id)).status == "ANCHORED"

    async def test_conflicting_ledger_record_is_never_overwritten(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case, t = await approved_case(factory, ledger, storage)
        anchor = await anchor_of(factory, t.id)
        planted_tx = ledger.plant_transfer(anchor.ledger_input_dict, payloadHash="9" * 64)
        before = (await counts(factory, case["parcel"]), await interests(factory, case["parcel"]))
        outcome = await deliver_transfer(factory, ledger, t.id)
        assert outcome is not None and outcome.status == "FAILED_PERMANENT"
        failed = await anchor_of(factory, t.id)
        assert failed.status == "FAILED_PERMANENT" and failed.last_error_class == "ANCHOR_CONFLICT"
        assert failed.fabric_tx_id is None
        assert ledger.transfers[anchor.anchor_key]["txId"] == planted_tx
        assert ledger.transfers[anchor.anchor_key]["payloadHash"] == "9" * 64
        assert ledger.transfer_submit_calls == 0
        assert "ANCHOR_CONFLICT" in await event_types(factory, t.id)
        # PostgreSQL stays the system of record: ownership is not rolled back.
        after = (await counts(factory, case["parcel"]), await interests(factory, case["parcel"]))
        assert after == before
        report = await verify(factory, ledger, t.id)
        assert report.result == "NOT_ANCHORED"

    async def test_ledger_outage_keeps_the_new_owner_and_recovers(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case, t = await approved_case(factory, ledger, storage)
        ledger.transfer_get_failures.append(FakeLedger.unavailable())
        outcome = await deliver_transfer(factory, ledger, t.id)
        assert outcome is not None and outcome.status == "FAILED_RETRYABLE"
        anchor = await anchor_of(factory, t.id)
        assert anchor.fabric_tx_id is None and ledger.transfer_write_count == 0
        # PostgreSQL is authoritative: the new owner stays, nothing is rolled back or faked.
        current = [i for i in await interests(factory, case["parcel"]) if i.is_current]
        assert [str(i.person_id) for i in current] == [case["recipient"]["person"]]
        assert (await certificate(factory, case["certificate"])).status == "SUPERSEDED"
        assert (await verify(factory, ledger, t.id)).result == "NOT_ANCHORED"
        waiting = await complete(factory, ledger, storage, t.id)
        assert waiting.status == "WAITING_FOR_TRANSFER_ANCHOR" and waiting.certificate is None
        assert (await counts(factory, case["parcel"]))["certificates"] == 1
        async with factory() as s:
            requeued = await transfers.retry_anchor(s, OFFICER, t.id)
        assert requeued.status == "PENDING"
        assert "ANCHOR_RETRY_REQUESTED" in await event_types(factory, t.id)
        # The ledger is back.
        outcome = await deliver_transfer(factory, ledger, t.id)
        assert outcome is not None and outcome.status == "ANCHORED"
        replacement = await complete(factory, ledger, storage, t.id)
        assert replacement.status == "PENDING_ANCHOR" and replacement.certificate is not None
        assert replacement.certificate.transfer_id == t.id
        async with factory() as s:
            with pytest.raises(transfers.TransferError) as exc:
                await transfers.retry_anchor(s, OFFICER, t.id)
        assert exc.value.code == "transfer_anchor_not_retryable"

    async def test_tampering_is_detected_and_blocks_the_replacement(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case, t = await approved_case(factory, ledger, storage)
        await deliver_transfer(factory, ledger, t.id)
        assert (await verify(factory, ledger, t.id)).result == "MATCH"
        key = f"xfer:v1:{t.id}"
        # 1. A ledger field differs.
        genuine = ledger.transfers[key]["ownershipStateHash"]
        ledger.transfers[key]["ownershipStateHash"] = "1" * 64
        report = await verify(factory, ledger, t.id)
        assert report.result == "MISMATCH" and report.checks["ledgerMatchesSnapshot"] is False
        assert (await complete(factory, ledger, storage, t.id)).status == (
            "TRANSFER_VERIFICATION_MISMATCH"
        )
        ledger.transfers[key]["ownershipStateHash"] = genuine
        # 2. The ledger no longer shows the previous certificate as superseded.
        cert_key = f"cert:v1:{case['certificate']}"
        supersession = ledger.supersessions.pop(cert_key)
        report = await verify(factory, ledger, t.id)
        assert report.result == "MISMATCH"
        assert report.checks["previousCertificateSuperseded"] is False
        ledger.supersessions[cert_key] = supersession
        # 3. The ledger record is missing.
        record = ledger.transfers.pop(key)
        assert (await verify(factory, ledger, t.id)).result == "ANCHOR_NOT_FOUND"
        ledger.transfers[key] = record
        # 4. The ledger cannot be read: unavailable is not invalid.
        ledger.transfer_get_failures.append(FakeLedger.unavailable())
        assert (await verify(factory, ledger, t.id)).result == "LEDGER_UNAVAILABLE"
        assert (await verify(factory, ledger, t.id)).result == "MATCH"
        # 5. The authoritative database is edited behind the guards.
        async with factory() as s, s.begin():
            await s.execute(text("ALTER TABLE ownership_interests DISABLE TRIGGER USER"))
            await s.execute(
                text(
                    "UPDATE ownership_interests SET start_date = start_date - 30 "
                    "WHERE id = CAST(:i AS uuid)"
                ),
                {"i": str(t.to_interest_id)},
            )
            await s.execute(text("ALTER TABLE ownership_interests ENABLE TRIGGER USER"))
        report = await verify(factory, ledger, t.id)
        assert report.result == "MISMATCH" and report.checks["liveMatchesSnapshot"] is False
        assert "VERIFICATION_MISMATCH" in await event_types(factory, t.id)
        assert (await complete(factory, ledger, storage, t.id)).status == (
            "TRANSFER_VERIFICATION_MISMATCH"
        )
        assert (await counts(factory, case["parcel"]))["certificates"] == 1


async def replaced_case(
    factory: Factory, ledger: FakeTransferLedger, storage: MemoryStorage, **kw: Any
) -> tuple[dict[str, Any], repo.TransferRow, cert_repo.CertificateRow]:
    """Approved, anchored, replacement certificate prepared (PENDING_ANCHOR)."""
    case, t = await approved_case(factory, ledger, storage, **kw)
    delivered = await deliver_transfer(factory, ledger, t.id)
    assert delivered is not None and delivered.status == "ANCHORED"
    result = await complete(factory, ledger, storage, t.id)
    assert result.status == "PENDING_ANCHOR" and result.certificate is not None
    return case, t, result.certificate


def pdf_text(pdf: bytes) -> str:
    raw = "".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(pdf)).pages)
    return raw.replace(" ", "").replace("\n", "")


# ---------------------------------------------------------------------------
# Replacement certificate (M8 pipeline, context TRANSFER) and supersession
# ---------------------------------------------------------------------------
class TestReplacementCertificate:
    async def test_replacement_is_issued_linked_and_valid(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case, t, pending = await replaced_case(factory, ledger, storage)
        old = await certificate(factory, case["certificate"])
        old_pdf = await certificates.load_artefact(storage, old)
        assert old_pdf is not None and bytes_sha256(old_pdf) == old.pdf_sha256
        outcome = await deliver_certificate(factory, ledger, pending.id)
        assert outcome is not None and outcome.status == "ANCHORED"
        new = await certificate(factory, pending.id)
        assert new.status == "ISSUED" and new.transfer_id == t.id
        assert new.supersedes_certificate_id == old.id
        assert new.certificate_number != old.certificate_number
        assert new.public_verification_id != old.public_verification_id
        assert new.issuance_context == "TRANSFER"
        snap = new.snapshot
        assert snap["snapshotSchema"] == "sl-dlrbvp/certificate-snapshot/v2"
        assert snap["templateVersion"] == "pr1-certificate-v2"
        assert snap["ownershipStateRef"] == t.to_ownership_state_ref
        assert [o["displayName"] for o in snap["owners"]] == ["Synthetic Recipient Ibrahim"]
        assert snap["transfer"] == {
            "transferId": str(t.id),
            "transferRef": t.transfer_ref,
            "transferAnchorKey": f"xfer:v1:{t.id}",
            "effectiveDate": t.effective_date.isoformat(),  # type: ignore[union-attr]
            "approvedAt": snap["transfer"]["approvedAt"],
            "previousCertificateNumber": old.certificate_number,
        }
        # The superseded certificate keeps its artefact byte-for-byte (#62).
        relinked = await certificate(factory, old.id)
        assert relinked.status == "SUPERSEDED" and relinked.superseded_by_certificate_id == new.id
        assert relinked.pdf_sha256 == old.pdf_sha256
        assert relinked.snapshot_canonical == old.snapshot_canonical
        assert await certificates.load_artefact(storage, relinked) == old_pdf
        assert "SUCCESSOR_LINKED" in await cert_history(factory, old.id)
        new_pdf = await certificates.load_artefact(storage, new)
        assert new_pdf is not None and bytes_sha256(new_pdf) == new.pdf_sha256
        flat = pdf_text(new_pdf)
        for required in (
            "PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE",
            "SL-DLRBVP Prototype Registry Authority",
            new.certificate_number,
            t.transfer_ref,
            old.certificate_number,
            "LEGAL VALIDATION REQUIRED",
        ):
            assert required.replace(" ", "") in flat, required
        for forbidden in ("National Land Commission", "Ministry of Lands"):
            assert forbidden.replace(" ", "") not in flat
        # Public verification: old SUPERSEDED (pointing at the successor number only),
        # new VALID with the owner masked server-side (ADR-0010).
        old_view = await public_result(factory, ledger, storage, old.public_verification_id)
        assert old_view.result == "SUPERSEDED"
        assert old_view.superseded_by == new.certificate_number and old_view.integrity is None
        new_view = await public_result(factory, ledger, storage, new.public_verification_id)
        assert new_view.result == "VALID" and new_view.integrity == "MATCH"
        assert new_view.owner_name is not None and "*" in new_view.owner_name
        assert "Recipient" not in new_view.owner_name and new_view.superseded_by is None
        async with factory() as s:
            checked = await public_verification.check_pdf(
                s,
                cfg(),
                ledger,
                storage,
                public_id=old.public_verification_id,
                payload=old_pdf,
                client="127.0.0.1",
            )
        assert checked.result == "MATCH" and checked.certificate_status == "SUPERSEDED"
        async with factory() as s:
            internal = await certificates.verify_certificate(
                s, cfg(), ledger, storage, new, principal=OFFICER, record_audit=False
            )
        assert internal.result == "MATCH" and internal.checks["transferVerified"] is True
        assert (await event_types(factory, t.id))[-2:] == [
            "REPLACEMENT_REQUESTED",
            "REPLACEMENT_ISSUED",
        ]
        assert "TRANSFER_REPLACEMENT_CERTIFICATE_ISSUED" in await audit_actions(factory, t.id)
        # Completion is idempotent: the worker and an officer converge on one certificate.
        again = await complete(factory, ledger, storage, t.id)
        assert again.status == "ISSUED" and again.certificate is not None
        assert again.certificate.id == new.id
        assert (await counts(factory, case["parcel"]))["certificates"] == 2

    async def test_each_owner_sees_only_their_own_certificate(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case, _, pending = await replaced_case(factory, ledger, storage)
        await deliver_certificate(factory, ledger, pending.id)
        async with factory() as s, s.begin():
            seen = {
                who: [c.id for c in await cert_repo.list_owned_by_subject(s, case[who]["subject"])]
                for who in ("owner", "recipient", "other")
            }
            assert await cert_repo.subject_holds_certificate(
                s, case["owner"]["subject"], case["certificate"]
            )
            assert not await cert_repo.subject_holds_certificate(
                s, case["owner"]["subject"], pending.id
            )
            assert not await cert_repo.subject_holds_certificate(
                s, case["recipient"]["subject"], case["certificate"]
            )
        assert seen == {"owner": [case["certificate"]], "recipient": [pending.id], "other": []}

    async def test_replacement_certificate_outage_is_retried(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case, t, pending = await replaced_case(factory, ledger, storage)
        ledger.cert_submit_failures.append(FakeLedger.unavailable())
        ledger.cert_get_failures.append(FakeLedger.unavailable())
        first = await deliver_certificate(factory, ledger, pending.id)
        assert first is not None and first.status == "FAILED_RETRYABLE"
        assert (await certificate(factory, pending.id)).status == "PENDING_ANCHOR"
        # The gap is visible, not hidden: old SUPERSEDED, new not yet valid.
        old = await certificate(factory, case["certificate"])
        assert old.status == "SUPERSEDED" and old.superseded_by_certificate_id is None
        view = await public_result(factory, ledger, storage, pending.public_verification_id)
        assert view.result == "INVALID"
        ledger.cert_submit_failures.clear()
        second = await deliver_certificate(factory, ledger, pending.id)
        assert second is not None and second.status == "ANCHORED"
        assert (await certificate(factory, pending.id)).status == "ISSUED"
        linked = await certificate(factory, case["certificate"])
        assert linked.superseded_by_certificate_id == pending.id
        assert "REPLACEMENT_ISSUED" in await event_types(factory, t.id)

    async def test_transfer_without_a_previous_certificate(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case, t, pending = await replaced_case(factory, ledger, storage, with_certificate=False)
        assert t.superseded_certificate_id is None
        record = ledger.transfers[f"xfer:v1:{t.id}"]
        assert record["previousCertificateKey"] == ""
        assert (
            json.loads((await anchor_of(factory, t.id)).canonical_payload)["previousCertificateKey"]
            is None
        )
        assert (await verify(factory, ledger, t.id)).result == "MATCH"
        await deliver_certificate(factory, ledger, pending.id)
        new = await certificate(factory, pending.id)
        assert new.status == "ISSUED" and new.supersedes_certificate_id is None
        assert new.snapshot["transfer"]["previousCertificateNumber"] is None
        assert (await counts(factory, case["parcel"]))["superseded"] == 0


# ---------------------------------------------------------------------------
# Database guards: the rules hold even if the service layer is bypassed
# ---------------------------------------------------------------------------
class TestDatabaseGuards:
    async def test_request_snapshot_and_terminal_states_are_immutable(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        t = (await request(factory, case)).transfer
        for sql in (
            "UPDATE ownership_transfers SET to_person_id = CAST(:o AS uuid) "
            "WHERE id = CAST(:t AS uuid)",
            "UPDATE ownership_transfers SET request_canonical = '{}' WHERE id = CAST(:t AS uuid)",
            "UPDATE ownership_transfers SET share_numerator = 1, share_denominator = 2 "
            "WHERE id = CAST(:t AS uuid)",
            "UPDATE ownership_transfers SET status = 'APPROVED' WHERE id = CAST(:t AS uuid)",
            "DELETE FROM ownership_transfers WHERE id = CAST(:t AS uuid)",
            "DELETE FROM ownership_transfer_events WHERE transfer_id = CAST(:t AS uuid)",
        ):
            async with factory() as s, s.begin():
                exc = await expect_db_error(
                    await s.connection(), sql, {"t": str(t.id), "o": case["other"]["person"]}
                )
            assert sqlstate(exc) in ("55000", "23514", "23503"), (sql, sqlstate(exc))
        _, approved = await approved_case(factory, ledger, storage)
        for sql in (
            "UPDATE ownership_transfers SET status = 'REJECTED' WHERE id = CAST(:t AS uuid)",
            "UPDATE ownership_transfers SET notes = 'edited' WHERE id = CAST(:t AS uuid)",
            "DELETE FROM ownership_transfer_decisions WHERE transfer_id = CAST(:t AS uuid)",
            "UPDATE ownership_transfer_decisions SET reason = 'x' "
            "WHERE transfer_id = CAST(:t AS uuid)",
            "DELETE FROM transfer_anchors WHERE transfer_id = CAST(:t AS uuid)",
            "UPDATE transfer_anchors SET payload_sha256 = repeat('0', 64) "
            "WHERE transfer_id = CAST(:t AS uuid)",
            "DELETE FROM ownership_interests WHERE transfer_id = CAST(:t AS uuid)",
            "UPDATE ownership_interests SET transfer_id = NULL WHERE transfer_id = CAST(:t AS uuid)",
        ):
            async with factory() as s, s.begin():
                exc = await expect_db_error(await s.connection(), sql, {"t": str(approved.id)})
            assert sqlstate(exc) in ("55000", "23514", "23503"), (sql, sqlstate(exc))

    async def test_ownership_and_certificate_changes_need_the_transfer(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage)
        submitted = (await request(factory, case)).transfer
        params = {
            "t": str(submitted.id),
            "i": str(submitted.from_interest_id),
            "c": str(case["certificate"]),
            "p": case["parcel"],
            "r": case["recipient"]["person"],
        }
        for sql in (
            # Not under review: no ownership may move on its behalf.
            "UPDATE ownership_interests SET is_current = false, end_date = CURRENT_DATE, "
            "end_reason = 'TRANSFER', closed_by_transfer_id = CAST(:t AS uuid), "
            "closed_by_subject = 'm9' WHERE id = CAST(:i AS uuid)",
            "INSERT INTO ownership_interests (parcel_id, person_id, interest_type, "
            "share_numerator, share_denominator, start_date, source_event, created_by_subject, "
            "transfer_id) VALUES (CAST(:p AS uuid), CAST(:r AS uuid), 'FREEHOLD_SOLE', 1, 1, "
            "CURRENT_DATE, 'TRANSFER', 'm9', CAST(:t AS uuid))",
            # A certificate is superseded only by an approved transfer naming it.
            "UPDATE certificates SET status = 'SUPERSEDED', superseded_at = now() "
            "WHERE id = CAST(:c AS uuid)",
        ):
            async with factory() as s, s.begin():
                exc = await expect_db_error(await s.connection(), sql, params)
            assert sqlstate(exc) in ("55000", "23514"), (sql, sqlstate(exc))
        reviewed = await under_review(factory, submitted)
        # APPROVED needs the old interest closed, the new one opened and a decision.
        async with factory() as s, s.begin():
            exc = await expect_db_error(
                await s.connection(),
                "UPDATE ownership_transfers SET status = 'APPROVED', approved_at = now(), "
                "effective_date = CURRENT_DATE, version = version + 1 "
                "WHERE id = CAST(:t AS uuid)",
                params,
            )
        assert sqlstate(exc) in ("55000", "23514")
        assert (await certificate(factory, case["certificate"])).status == "ISSUED"
        assert reviewed.status == "UNDER_REVIEW"

    async def test_recipient_code_is_unique_and_immutable(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case = await issued_case(factory, ledger, storage, with_certificate=False)
        codes = await rows(factory, "SELECT transfer_recipient_ref FROM citizen_profiles", {})
        values = [c[0] for c in codes]
        assert len(values) == len(set(values)) and all(
            transfers.RECIPIENT_CODE_PATTERN.fullmatch(v) for v in values
        )
        for sql, code in (
            (
                "UPDATE citizen_profiles SET transfer_recipient_ref = :v WHERE keycloak_subject = :s",
                case["recipient"]["code"],
            ),
            (
                "UPDATE citizen_profiles SET transfer_recipient_ref = :v WHERE keycloak_subject = :s",
                "RCP-AAAA-BBBB-CCCC",
            ),
        ):
            async with factory() as s, s.begin():
                exc = await expect_db_error(
                    await s.connection(), sql, {"v": code, "s": case["owner"]["subject"]}
                )
            assert sqlstate(exc) in ("55000", "23505"), sqlstate(exc)
        async with factory() as s, s.begin():
            conn = await s.connection()
            person = (
                await conn.execute(
                    text("INSERT INTO persons (display_name) VALUES ('Synthetic X') RETURNING id")
                )
            ).scalar_one()
            exc = await expect_db_error(
                conn,
                "INSERT INTO citizen_profiles (keycloak_subject, person_id, transfer_recipient_ref) "
                "VALUES (:s, CAST(:p AS uuid), 'not-a-code')",
                {"s": f"m9-bad-ref-{uuid4().hex[:6]}", "p": str(person)},
            )
        assert sqlstate(exc) == "23514", sqlstate(exc)

    async def test_replacement_cannot_be_prepared_before_the_anchor(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger, storage = FakeTransferLedger(), MemoryStorage()
        case, t = await approved_case(factory, ledger, storage)
        assert t.effective_date is not None and t.approved_at is not None
        context = certificates.ReplacementContext(
            transfer_id=t.id,
            transfer_ref=t.transfer_ref,
            transfer_anchor_key=f"xfer:v1:{t.id}",
            ownership_state_ref=t.to_ownership_state_ref,
            effective_date=t.effective_date,
            approved_at=t.approved_at,
            supersedes_certificate_id=t.superseded_certificate_id,
            previous_certificate_number=None,
        )
        async with factory() as s:
            with pytest.raises(certificates.CertificateError) as exc:
                await certificates._prepare(
                    s, cfg(), OFFICER, UUID(case["parcel"]), "m9-early", "0" * 64, context
                )
        assert "transfer_not_anchored" in exc.value.details["problems"]
        assert (await counts(factory, case["parcel"]))["certificates"] == 1
        # The superseded certificate's successor link cannot be forged either.
        async with factory() as s, s.begin():
            exc2 = await expect_db_error(
                await s.connection(),
                "UPDATE certificates SET superseded_by_certificate_id = id "
                "WHERE id = CAST(:c AS uuid)",
                {"c": str(case["certificate"])},
            )
        assert sqlstate(exc2) in ("55000", "23514", "23503")


# ---------------------------------------------------------------------------
# Migration policy: 0011 -> 0012 on a populated M8 database
# ---------------------------------------------------------------------------
M9_PRESERVED_TABLES = (
    "parcels",
    "ownership_interests",
    "ownership_history",
    "registration_decisions",
    "registration_anchors",
    "blockchain_transactions",
    "citizen_profiles",
    "audit_events",
)


class TestM9MigrationPolicy:
    def test_m9_downgrade_is_refused(self, fresh_database: ScratchDatabase) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "head").returncode == 0
        refused = alembic(url, "downgrade", "0011_m8_certificates")
        assert refused.returncode != 0
        assert "intentionally refuses downgrade" in refused.stderr


class TestUpgradeFromM8:
    def test_populated_m8_database_upgrades_preserving_history(
        self, fresh_database: ScratchDatabase
    ) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "0011_m8_certificates").returncode == 0
        ledger = FakeLedger()

        async def snapshot_rows() -> tuple[dict[str, int], list[Any], list[Any]]:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as c:
                    counted = {
                        # Table names come from the fixed tuple above, never from input.
                        t: (await c.execute(text(f"SELECT count(*) FROM {t}"))).scalar()  # noqa: S608
                        for t in M9_PRESERVED_TABLES
                    }
                    owned = list(
                        (
                            await c.execute(
                                text(
                                    "SELECT id, parcel_id, person_id, is_current, start_date, "
                                    "end_date, source_event FROM ownership_interests ORDER BY id"
                                )
                            )
                        ).all()
                    )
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
                return counted, owned, anchors
            finally:
                await engine.dispose()

        async def populate() -> None:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.begin() as c:
                    await seed(c, CRS)
                factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
                for _ in range(2):
                    async with factory() as s, s.begin():
                        conn = await s.connection()
                        reg = await register_case(conn, next_origin())
                        await conn.execute(
                            text(
                                "INSERT INTO citizen_profiles (keycloak_subject, person_id) "
                                "SELECT :s, applicant_person_id FROM registration_applications "
                                "WHERE id = CAST(:a AS uuid)"
                            ),
                            {"s": f"m9-upgrade-{uuid4().hex[:8]}", "a": reg["app"]},
                        )
                    await snapshot(factory, reg["parcel"])
                    outcome = await attempt(factory, ledger, reg["parcel"])
                    assert outcome is not None and outcome.status == "ANCHORED"
            finally:
                await engine.dispose()

        # The 0011 schema predates the PR2-M1 audit context columns (0013).
        with pre_pr2_audit_schema():
            asyncio.run(populate())
        before = asyncio.run(snapshot_rows())
        assert before[0]["registration_anchors"] >= 2 and before[0]["citizen_profiles"] >= 2
        upgraded = alembic(url, "upgrade", "head")
        assert upgraded.returncode == 0, upgraded.stderr[-2000:]
        assert asyncio.run(snapshot_rows()) == before

        async def check_new_columns() -> None:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as c:
                    refs = [
                        r[0]
                        for r in await c.execute(
                            text("SELECT transfer_recipient_ref FROM citizen_profiles")
                        )
                    ]
                    assert len(refs) == len(set(refs)) == before[0]["citizen_profiles"]
                    assert all(transfers.RECIPIENT_CODE_PATTERN.fullmatch(r) for r in refs)
                    moved = await c.execute(
                        text(
                            "SELECT count(*) FROM ownership_interests "
                            "WHERE transfer_id IS NOT NULL OR closed_by_transfer_id IS NOT NULL"
                        )
                    )
                    assert moved.scalar() == 0
                    assert (
                        await c.execute(text("SELECT count(*) FROM ownership_transfers"))
                    ).scalar() == 0
                    revision = (
                        await c.execute(text("SELECT version_num FROM alembic_version"))
                    ).scalar()
                    # Upgraded to head, which moves on with later milestones (PR2-M1: 0013).
                    assert revision == EXPECTED_SCHEMA_REVISION
            finally:
                await engine.dispose()

        asyncio.run(check_new_columns())
