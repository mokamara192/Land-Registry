"""PR1-M7 anchoring: database guards, state machine, recovery, verification.

Real PostGIS throughout. The ledger is the TEST-ONLY `FakeLedger` double so
failure modes can be scripted deterministically; the same flows against the
real Fabric network are in tests/integration/test_m7_fabric_ledger.py.
"""

from __future__ import annotations

import asyncio
import itertools
from collections.abc import AsyncIterator, Iterator
from typing import Any
from uuid import UUID

import pytest
from app.blockchain.canonical import sha256_hex
from app.core.config import Settings, get_settings
from app.core.security import Principal
from app.db.seed import seed
from app.gis.crs import MeasurementCrs
from app.repositories import anchoring as repo
from app.services import anchoring
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from tests.db.conftest import ScratchDatabase, alembic, constraint, expect_db_error, sqlstate
from tests.db.m6_helpers import scalar
from tests.db.m7_helpers import FakeLedger, register_case

CRS = MeasurementCrs(4326, 32628, -18.0, -12.0)
OFFICER = Principal(
    subject="m7-officer",
    username="m7-officer",
    email=None,
    roles=frozenset({"land_officer"}),
    client_id="m7-test",
)
WORKER = "worker:m7-test"
#: A clear strip inside the synthetic WAU boundary, away from every seed parcel.
_slots = itertools.count()


def next_origin() -> tuple[float, float]:
    return (round(-13.2800 + next(_slots) * 0.0005, 7), 8.3950)


def settings(**override: Any) -> Settings:
    base = {
        "fabric_enabled": False,
        "anchor_retry_base_seconds": 0.0,
        "anchor_retry_cap_seconds": 0.0,
        "anchor_max_attempts": 20,
        "anchor_lease_seconds": 120.0,
    }
    base.update(override)
    return get_settings().model_copy(update=base)


# ---------------------------------------------------------------------------
# Fixtures: one committed, seeded scratch database for the state-machine tests
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def m7_db(postgis_available: None) -> Iterator[ScratchDatabase]:
    db = ScratchDatabase("m7")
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
async def factory(m7_db: ScratchDatabase) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(m7_db.url, poolclass=NullPool)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    finally:
        await engine.dispose()


async def new_case(factory: async_sessionmaker[AsyncSession], **kw: Any) -> dict[str, str]:
    async with factory() as s, s.begin():
        conn = await s.connection()
        return await register_case(conn, next_origin(), **kw)


async def snapshot(factory: async_sessionmaker[AsyncSession], parcel: str) -> repo.AnchorRow:
    async with factory() as s:
        result = await anchoring.request_anchor(s, settings(), OFFICER, UUID(parcel))
        return result.anchor


async def attempt(
    factory: async_sessionmaker[AsyncSession],
    ledger: FakeLedger,
    parcel: str,
    cfg: Settings | None = None,
) -> anchoring.ProcessOutcome | None:
    """Claim the parcel's anchor (if due) and run one attempt, as the worker does."""
    cfg = cfg or settings()
    async with factory() as s:
        async with s.begin():
            current = await repo.find_anchor_for_parcel(s, UUID(parcel))
            assert current is not None
            claimed = await repo.claim(
                s, worker_id=WORKER, lease_seconds=cfg.anchor_lease_seconds, anchor_id=current.id
            )
        if claimed is None:
            return None
        return await anchoring.process_claimed(s, cfg, ledger, claimed, WORKER)


async def state(factory: async_sessionmaker[AsyncSession], parcel: str) -> dict[str, Any]:
    async with factory() as s, s.begin():
        anchor = await repo.find_anchor_for_parcel(s, UUID(parcel))
        row = (
            await s.execute(
                text("SELECT status, ledger_status FROM parcels WHERE id = CAST(:p AS uuid)"),
                {"p": parcel},
            )
        ).one()
        attempts = await repo.list_attempts(s, anchor.id) if anchor else []
    return {
        "anchor": anchor,
        "parcel": row.status,
        "ledger": row.ledger_status,
        "attempts": attempts,
    }


async def audit_actions(factory: async_sessionmaker[AsyncSession], anchor_id: UUID) -> list[str]:
    async with factory() as s, s.begin():
        rows = await s.execute(
            text(
                "SELECT action FROM audit_events WHERE resource_id = CAST(:a AS uuid) "
                "ORDER BY occurred_at, id"
            ),
            {"a": str(anchor_id)},
        )
        return [r.action for r in rows]


# ---------------------------------------------------------------------------
# Database guards (rolled-back connection)
# ---------------------------------------------------------------------------
async def _guarded_snapshot(conn: AsyncConnection) -> dict[str, str]:
    ids = await register_case(conn, next_origin())
    session = AsyncSession(bind=conn, join_transaction_mode="create_savepoint")
    try:
        anchor, created = await anchoring.ensure_snapshot(
            session, settings(), OFFICER, UUID(ids["parcel"])
        )
        # Releases only the session's savepoint; the test's outer transaction
        # still rolls everything back.
        await session.commit()
    finally:
        await session.close()
    assert created
    ids["anchor"] = str(anchor.id)
    return ids


class TestSchemaGuards:
    async def test_new_snapshot_is_pending_and_mirrored(self, seeded: AsyncConnection) -> None:
        ids = await _guarded_snapshot(seeded)
        row = (
            await seeded.execute(
                text(
                    """
                    SELECT a.status, a.attempt_count, p.ledger_status, p.status AS parcel_status,
                           a.payload_sha256 = encode(sha256(convert_to(a.canonical_payload,
                               'UTF8')), 'hex') AS self_consistent
                      FROM registration_anchors a JOIN parcels p ON p.id = a.parcel_id
                     WHERE a.id = CAST(:a AS uuid)
                    """
                ),
                {"a": ids["anchor"]},
            )
        ).one()
        assert (row.status, row.attempt_count, row.ledger_status) == ("PENDING", 0, "PENDING")
        assert row.parcel_status == "REGISTERED" and row.self_consistent

    async def test_snapshot_requires_an_approved_registered_parcel(
        self, seeded: AsyncConnection
    ) -> None:
        ids = await _guarded_snapshot(seeded)
        provisional = await scalar(
            seeded, "SELECT id FROM parcels WHERE parcel_ref = 'SL-WAU-900001'"
        )
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO registration_anchors
                (anchor_key, anchor_schema, parcel_id, registration_decision_id,
                 registration_application_id, ownership_state_ref, canonical_payload,
                 ownership_state_canonical, payload_sha256, geometry_sha256,
                 ownership_state_sha256, ledger_input, channel_name, chaincode_name,
                 requested_by_subject)
            SELECT 'reg:v1:' || d.id, a.anchor_schema, CAST(:p AS uuid), d.id,
                   d.application_id, 'osr:v1:' || d.id, a.canonical_payload,
                   a.ownership_state_canonical, a.payload_sha256, a.geometry_sha256,
                   a.ownership_state_sha256, a.ledger_input, 'landchannel', 'landregistry', 't'
              FROM registration_anchors a JOIN registration_decisions d
                ON d.id = a.registration_decision_id
             WHERE a.id = CAST(:a AS uuid)
            """,
            {"p": str(provisional), "a": ids["anchor"]},
        )
        assert sqlstate(exc) in ("55000", "23505")

    async def test_stored_hash_must_be_the_hash_of_the_document(
        self, seeded: AsyncConnection
    ) -> None:
        ids = await register_case(seeded, next_origin())
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO registration_anchors
                (anchor_key, anchor_schema, parcel_id, registration_decision_id,
                 registration_application_id, ownership_state_ref, canonical_payload,
                 ownership_state_canonical, payload_sha256, geometry_sha256,
                 ownership_state_sha256, ledger_input, channel_name, chaincode_name,
                 requested_by_subject)
            VALUES ('reg:v1:' || :d, 'sl-dlrbvp/registration-anchor/v1', CAST(:p AS uuid),
                    CAST(:d AS uuid), CAST(:a AS uuid), 'osr:v1:' || :d, '{"x":"1"}', '{}',
                    repeat('a', 64), repeat('b', 64),
                    encode(sha256(convert_to('{}', 'UTF8')), 'hex'), '{}', 'landchannel',
                    'landregistry', 't')
            """,
            {"d": ids["decision"], "p": ids["parcel"], "a": ids["app"]},
        )
        assert (sqlstate(exc), constraint(exc)) == (
            "23514",
            "registration_anchors_payload_hash_matches",
        )

    async def test_snapshot_is_immutable_and_never_deleted(self, seeded: AsyncConnection) -> None:
        ids = await _guarded_snapshot(seeded)
        for sql in (
            "UPDATE registration_anchors SET canonical_payload = '{}' WHERE id = CAST(:a AS uuid)",
            "UPDATE registration_anchors SET ledger_input = '{}' WHERE id = CAST(:a AS uuid)",
            "UPDATE registration_anchors SET geometry_sha256 = repeat('c', 64) "
            "WHERE id = CAST(:a AS uuid)",
            "DELETE FROM registration_anchors WHERE id = CAST(:a AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"a": ids["anchor"]})
            assert sqlstate(exc) == "55000", sql

    async def test_transition_matrix_is_enforced(self, seeded: AsyncConnection) -> None:
        ids = await _guarded_snapshot(seeded)
        exc = await expect_db_error(
            seeded,
            "UPDATE registration_anchors SET status = 'ANCHORED' WHERE id = CAST(:a AS uuid)",
            {"a": ids["anchor"]},
        )
        assert (sqlstate(exc), constraint(exc)) == ("23514", "registration_anchors_anchored_shape")
        await seeded.execute(
            text(
                "UPDATE registration_anchors SET status = 'FAILED_PERMANENT' WHERE id = CAST(:a AS uuid)"
            ),
            {"a": ids["anchor"]},
        )
        for illegal in ("SUBMITTED", "FAILED_RETRYABLE"):
            exc = await expect_db_error(
                seeded,
                "UPDATE registration_anchors SET status = :s WHERE id = CAST(:a AS uuid)",
                {"a": ids["anchor"], "s": illegal},
            )
            assert sqlstate(exc) == "55000", illegal
        await seeded.execute(
            text("UPDATE registration_anchors SET status = 'PENDING' WHERE id = CAST(:a AS uuid)"),
            {"a": ids["anchor"]},
        )
        await seeded.execute(
            text(
                "UPDATE registration_anchors SET status = 'ANCHORED', fabric_tx_id = repeat('f', 64), "
                "confirmed_at = now() WHERE id = CAST(:a AS uuid)"
            ),
            {"a": ids["anchor"]},
        )
        for sql in (
            "UPDATE registration_anchors SET status = 'PENDING' WHERE id = CAST(:a AS uuid)",
            "UPDATE registration_anchors SET fabric_tx_id = repeat('e', 64) "
            "WHERE id = CAST(:a AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"a": ids["anchor"]})
            assert sqlstate(exc) == "55000", sql

    async def test_parcel_ledger_status_must_mirror_its_anchor(
        self, seeded: AsyncConnection
    ) -> None:
        ids = await _guarded_snapshot(seeded)
        for target in ("SUBMITTED", "ANCHORED", "NOT_ANCHORED"):
            exc = await expect_db_error(
                seeded,
                "UPDATE parcels SET ledger_status = :s WHERE id = CAST(:p AS uuid)",
                {"p": ids["parcel"], "s": target},
            )
            assert sqlstate(exc) == "55000", target

    async def test_attempt_outcome_is_written_once(self, seeded: AsyncConnection) -> None:
        ids = await _guarded_snapshot(seeded)
        attempt_id = await scalar(
            seeded,
            """
            INSERT INTO blockchain_transactions
                (anchor_id, attempt_no, operation, channel_name, chaincode_name,
                 chaincode_function, worker_id)
            VALUES (CAST(:a AS uuid), 1, 'SUBMIT', 'landchannel', 'landregistry',
                    'AnchorRegistration', 'w') RETURNING id
            """,
            {"a": ids["anchor"]},
        )
        await seeded.execute(
            text(
                "UPDATE blockchain_transactions SET finished_at = now(), outcome = 'COMMITTED' "
                "WHERE id = CAST(:i AS uuid)"
            ),
            {"i": str(attempt_id)},
        )
        for sql in (
            "UPDATE blockchain_transactions SET outcome = 'FAILED', error_class = 'X_Y_Z' "
            "WHERE id = CAST(:i AS uuid)",
            "DELETE FROM blockchain_transactions WHERE id = CAST(:i AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"i": str(attempt_id)})
            assert sqlstate(exc) == "55000", sql


# ---------------------------------------------------------------------------
# State machine against the test double (committed database)
# ---------------------------------------------------------------------------
class TestStateMachine:
    async def test_happy_path_anchors_once_with_full_evidence(self, factory) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        ledger = FakeLedger()
        anchor = await snapshot(factory, case["parcel"])
        outcome = await attempt(factory, ledger, case["parcel"])
        assert outcome is not None and outcome.status == "ANCHORED"
        st = await state(factory, case["parcel"])
        a = st["anchor"]
        assert (st["parcel"], st["ledger"], a.status) == ("REGISTERED", "ANCHORED", "ANCHORED")
        assert a.fabric_tx_id and len(a.fabric_tx_id) == 64 and a.block_number is not None
        assert a.confirmed_at is not None and a.locked_by is None
        assert [(t.operation, t.outcome) for t in st["attempts"]] == [
            ("RECONCILE", "NOT_ON_LEDGER"),
            ("SUBMIT", "COMMITTED"),
        ]
        assert ledger.write_count == 1
        assert await attempt(factory, ledger, case["parcel"]) is None  # terminal, not claimable
        assert await audit_actions(factory, anchor.id) == [
            "ANCHOR_SNAPSHOT_CREATED",
            "ANCHOR_CONFIRMED",
        ]

    async def test_outage_never_touches_the_registration(self, factory) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        ledger = FakeLedger()
        ledger.get_failures.append(FakeLedger.unavailable())
        await snapshot(factory, case["parcel"])
        cfg = settings(anchor_retry_base_seconds=60.0, anchor_retry_cap_seconds=300.0)
        outcome = await attempt(factory, ledger, case["parcel"], cfg)
        assert outcome is not None and outcome.status == "FAILED_RETRYABLE"
        st = await state(factory, case["parcel"])
        assert st["parcel"] == "REGISTERED" and st["ledger"] == "FAILED_RETRYABLE"
        assert st["anchor"].last_error_class == "PEER_UNAVAILABLE"
        # Backoff honoured: not due for another minute.
        assert await attempt(factory, ledger, case["parcel"], cfg) is None
        assert ledger.submit_calls == 0

    async def test_retryable_failure_then_recovery(self, factory) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        ledger = FakeLedger()
        ledger.submit_failures.append(FakeLedger.unavailable())
        await snapshot(factory, case["parcel"])
        first = await attempt(factory, ledger, case["parcel"])
        assert first is not None and first.status == "FAILED_RETRYABLE"
        second = await attempt(factory, ledger, case["parcel"])
        assert second is not None and second.status == "ANCHORED"
        st = await state(factory, case["parcel"])
        assert st["anchor"].attempt_count == 2 and ledger.write_count == 1

    async def test_unknown_outcome_is_reconciled_not_resubmitted(self, factory) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        ledger = FakeLedger()
        ledger.lose_next_response = True
        await snapshot(factory, case["parcel"])
        first = await attempt(factory, ledger, case["parcel"])
        assert first is not None and first.status == "FAILED_RETRYABLE"
        st = await state(factory, case["parcel"])
        assert st["anchor"].last_error_class == "UNKNOWN_OUTCOME"
        second = await attempt(factory, ledger, case["parcel"])
        assert second is not None and second.status == "ANCHORED"
        st = await state(factory, case["parcel"])
        assert ledger.submit_calls == 1 and ledger.write_count == 1
        assert st["attempts"][-1].operation == "RECONCILE"
        assert st["attempts"][-1].outcome == "FOUND_ON_LEDGER"
        assert st["anchor"].fabric_tx_id == ledger.anchors[st["anchor"].anchor_key]["txId"]

    async def test_worker_crash_after_submit_is_recovered_from_the_ledger(self, factory) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        ledger = FakeLedger()
        anchor = await snapshot(factory, case["parcel"])
        # Simulate a worker that recorded SUBMITTED, reached the ledger, then died.
        async with factory() as s, s.begin():
            claimed = await repo.claim(
                s, worker_id="worker:dead", lease_seconds=120, anchor_id=anchor.id
            )
            assert claimed is not None
            await repo.update_anchor(
                s, anchor.id, "worker:dead", status="SUBMITTED", attempt_count=1
            )
            await repo.set_parcel_ledger_status(s, UUID(case["parcel"]), "SUBMITTED")
            await repo.insert_attempt(
                s,
                anchor=claimed,
                attempt_no=1,
                operation="SUBMIT",
                function="AnchorRegistration",
                worker_id="worker:dead",
                correlation_id=None,
            )
        ledger.plant(claimed.ledger_input_dict)
        # While the dead worker's lease is live, nobody may take the anchor.
        assert await attempt(factory, ledger, case["parcel"]) is None
        async with factory() as s, s.begin():
            await s.execute(
                text(
                    "UPDATE registration_anchors SET locked_until = now() - interval '1 second' "
                    "WHERE id = CAST(:a AS uuid)"
                ),
                {"a": str(anchor.id)},
            )
        outcome = await attempt(factory, ledger, case["parcel"])
        assert outcome is not None and outcome.status == "ANCHORED"
        st = await state(factory, case["parcel"])
        assert ledger.submit_calls == 0
        assert [(t.operation, t.outcome) for t in st["attempts"]] == [
            ("SUBMIT", "ABANDONED"),
            ("RECONCILE", "FOUND_ON_LEDGER"),
        ]

    async def test_permanent_failure_then_officer_retry(self, factory) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        ledger = FakeLedger()
        ledger.submit_failures.append(FakeLedger.invalid())
        anchor = await snapshot(factory, case["parcel"])
        first = await attempt(factory, ledger, case["parcel"])
        assert first is not None and first.status == "FAILED_PERMANENT"
        assert await attempt(factory, ledger, case["parcel"]) is None
        async with factory() as s:
            retried = await anchoring.request_anchor(s, settings(), OFFICER, UUID(case["parcel"]))
        assert retried.reset_from == "FAILED_PERMANENT" and retried.anchor.status == "PENDING"
        second = await attempt(factory, ledger, case["parcel"])
        assert second is not None and second.status == "ANCHORED"
        actions = await audit_actions(factory, anchor.id)
        assert "ANCHOR_RETRY_REQUESTED" in actions and actions[-1] == "ANCHOR_CONFIRMED"

    async def test_ledger_conflict_is_permanent_and_never_overwritten(self, factory) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        ledger = FakeLedger()
        anchor = await snapshot(factory, case["parcel"])
        ledger.plant(anchor.ledger_input_dict, payloadHash="0" * 64)
        outcome = await attempt(factory, ledger, case["parcel"])
        assert outcome is not None and outcome.status == "FAILED_PERMANENT"
        st = await state(factory, case["parcel"])
        assert st["anchor"].last_error_class == "ANCHOR_CONFLICT"
        assert ledger.submit_calls == 0
        assert ledger.anchors[anchor.anchor_key]["payloadHash"] == "0" * 64

    async def test_retry_budget_is_bounded(self, factory) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        ledger = FakeLedger()
        ledger.submit_failures.extend([FakeLedger.unavailable(), FakeLedger.unavailable()])
        cfg = settings(anchor_max_attempts=2)
        await snapshot(factory, case["parcel"])
        first = await attempt(factory, ledger, case["parcel"], cfg)
        second = await attempt(factory, ledger, case["parcel"], cfg)
        assert (first and first.status, second and second.status) == (
            "FAILED_RETRYABLE",
            "FAILED_PERMANENT",
        )
        st = await state(factory, case["parcel"])
        assert st["anchor"].last_error_class == "RETRY_EXHAUSTED"

    async def test_concurrent_requests_and_claims_converge(self, factory) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)

        async def request() -> repo.AnchorRow:
            return await snapshot(factory, case["parcel"])

        first, second = await asyncio.gather(request(), request())
        assert first.id == second.id
        async with factory() as s, s.begin():
            count = (
                await s.execute(
                    text(
                        "SELECT count(*) FROM registration_anchors WHERE parcel_id = CAST(:p AS uuid)"
                    ),
                    {"p": case["parcel"]},
                )
            ).scalar()
        assert count == 1

        async def claim(worker: str) -> repo.AnchorRow | None:
            async with factory() as s, s.begin():
                return await repo.claim(s, worker_id=worker, lease_seconds=120, anchor_id=first.id)

        claims = await asyncio.gather(claim("worker:a"), claim("worker:b"))
        assert sum(c is not None for c in claims) == 1

    async def test_discovery_snapshots_registered_parcels(self, factory) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        async with factory() as s, s.begin():
            found = await repo.discover_unanchored(s, limit=500)
        assert UUID(case["parcel"]) in found
        async with factory() as s, s.begin():
            _, created = await anchoring.ensure_snapshot(
                s, settings(), anchoring.SYSTEM_WORKER, UUID(case["parcel"])
            )
        assert created
        async with factory() as s, s.begin():
            again = await repo.discover_unanchored(s, limit=500)
        assert UUID(case["parcel"]) not in again


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------
class TestVerification:
    async def _anchored(self, factory, ledger: FakeLedger) -> dict[str, str]:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        await snapshot(factory, case["parcel"])
        outcome = await attempt(factory, ledger, case["parcel"])
        assert outcome is not None and outcome.status == "ANCHORED"
        return case

    async def _verify(
        self, factory, ledger: FakeLedger, parcel: str
    ) -> anchoring.VerificationReport:  # type: ignore[no-untyped-def]
        async with factory() as s:
            return await anchoring.verify_parcel(s, settings(), ledger, OFFICER, UUID(parcel))

    async def test_match(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger = FakeLedger()
        case = await self._anchored(factory, ledger)
        report = await self._verify(factory, ledger, case["parcel"])
        assert report.result == "MATCH", report.detail
        assert all(v is True for v in report.checks.values())

    async def test_not_anchored(self, factory) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        report = await self._verify(factory, FakeLedger(), case["parcel"])
        assert report.result == "NOT_ANCHORED"

    async def test_ledger_unavailable_changes_nothing(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger = FakeLedger()
        case = await self._anchored(factory, ledger)
        before = (await state(factory, case["parcel"]))["anchor"].version
        ledger.get_failures.append(FakeLedger.unavailable())
        report = await self._verify(factory, ledger, case["parcel"])
        assert report.result == "LEDGER_UNAVAILABLE"
        after = await state(factory, case["parcel"])
        assert after["anchor"].version == before and after["ledger"] == "ANCHORED"

    async def test_anchor_not_found(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger = FakeLedger()
        case = await self._anchored(factory, ledger)
        ledger.anchors.clear()
        report = await self._verify(factory, ledger, case["parcel"])
        assert report.result == "ANCHOR_NOT_FOUND"

    async def test_tampered_registration_is_a_mismatch_and_is_not_repaired(self, factory) -> None:  # type: ignore[no-untyped-def]
        ledger = FakeLedger()
        case = await self._anchored(factory, ledger)
        # Disposable scratch database: simulate an out-of-band edit of the record.
        async with factory() as s, s.begin():
            await s.execute(
                text("UPDATE parcels SET land_use = 'COMMERCIAL' WHERE id = CAST(:p AS uuid)"),
                {"p": case["parcel"]},
            )
        report = await self._verify(factory, ledger, case["parcel"])
        assert report.result == "MISMATCH"
        assert report.checks["liveMatchesSnapshot"] is False
        assert report.checks["ledgerMatchesSnapshot"] is True
        assert report.checks["geometryHashMatches"] is True
        assert report.recomputed_payload_sha256 != report.expected_payload_sha256
        st = await state(factory, case["parcel"])
        assert st["ledger"] == "ANCHORED"  # nothing was "fixed" in either direction
        async with factory() as s, s.begin():
            land_use = (
                await s.execute(
                    text("SELECT land_use FROM parcels WHERE id = CAST(:p AS uuid)"),
                    {"p": case["parcel"]},
                )
            ).scalar()
        assert land_use == "COMMERCIAL"


# ---------------------------------------------------------------------------
# Scope boundaries
# ---------------------------------------------------------------------------
class TestNoM8M9SideEffects:
    async def test_anchoring_creates_no_certificate_transfer_or_ownership_change(
        self, factory
    ) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        async with factory() as s, s.begin():
            before = (
                await s.execute(
                    text(
                        "SELECT id, is_current, interest_type FROM ownership_interests "
                        "WHERE parcel_id = CAST(:p AS uuid) ORDER BY id"
                    ),
                    {"p": case["parcel"]},
                )
            ).all()
        ledger = FakeLedger()
        await snapshot(factory, case["parcel"])
        await attempt(factory, ledger, case["parcel"])
        async with factory() as s, s.begin():
            after = (
                await s.execute(
                    text(
                        "SELECT id, is_current, interest_type FROM ownership_interests "
                        "WHERE parcel_id = CAST(:p AS uuid) ORDER BY id"
                    ),
                    {"p": case["parcel"]},
                )
            ).all()
            app_status = (
                await s.execute(
                    text(
                        "SELECT status FROM registration_applications WHERE id = CAST(:a AS uuid)"
                    ),
                    {"a": case["app"]},
                )
            ).scalar()
            # PR1-M8 added the certificates table; anchoring itself still creates
            # no certificate, and no transfer table exists (M9).
            for table in ("transfers", "qr_codes"):
                assert (
                    await s.execute(text("SELECT to_regclass(:t)"), {"t": table})
                ).scalar() is None
            assert (
                await s.execute(
                    text("SELECT count(*) FROM certificates WHERE parcel_id = CAST(:p AS uuid)"),
                    {"p": case["parcel"]},
                )
            ).scalar() == 0
        assert before == after and app_status == "REGISTERED"


# ---------------------------------------------------------------------------
# Migration 0009 -> 0010 on a populated M6 database
# ---------------------------------------------------------------------------
class TestUpgradeFromM6:
    def test_populated_m6_database_upgrades_without_backfill(
        self, fresh_database: ScratchDatabase
    ) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "0009_m6_officer_registration").returncode == 0
        tables = (
            "parcels",
            "ownership_interests",
            "registration_decisions",
            "registration_applications",
            "audit_events",
            "application_events",
        )

        async def populate() -> dict[str, int]:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.begin() as c:
                    await seed(c, CRS)
                    await register_case(c, next_origin())
                async with engine.connect() as c:
                    return {
                        t: (await c.execute(text(f"SELECT count(*) FROM {t}"))).scalar()  # noqa: S608
                        for t in tables
                    }
            finally:
                await engine.dispose()

        before = asyncio.run(populate())
        upgraded = alembic(url, "upgrade", "head")
        assert upgraded.returncode == 0, upgraded.stderr[-2000:]

        async def check() -> None:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as c:
                    for t, n in before.items():
                        assert (await c.execute(text(f"SELECT count(*) FROM {t}"))).scalar() == n, t  # noqa: S608
                    assert (
                        await c.execute(
                            text(
                                "SELECT count(*) FROM parcels WHERE ledger_status <> 'NOT_ANCHORED'"
                            )
                        )
                    ).scalar() == 0
                    assert (
                        await c.execute(text("SELECT count(*) FROM registration_anchors"))
                    ).scalar() == 0
                factory = async_sessionmaker(engine, expire_on_commit=False)
                async with factory() as s, s.begin():
                    pending = await repo.discover_unanchored(s, limit=100)
                assert len(pending) >= 2  # seed SL-WAU-996005 + the case above
                for parcel in pending:
                    async with factory() as s, s.begin():
                        anchor, created = await anchoring.ensure_snapshot(
                            s, settings(), anchoring.SYSTEM_WORKER, parcel
                        )
                    assert created and sha256_hex(anchor.canonical_payload) == anchor.payload_sha256
            finally:
                await engine.dispose()

        asyncio.run(check())
