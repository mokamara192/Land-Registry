"""Builders and a test-only ledger double for PR1-M7 tests.

`FakeLedger` exists ONLY in tests. It mirrors the chaincode's documented
semantics (idempotent business key, conflict refusal) so the backend state
machine can be driven through failure modes deterministically. The real
ledger is exercised separately by tests/integration/test_m7_fabric_ledger.py,
against the development Fabric network; nothing in the product uses this.
"""

from __future__ import annotations

import hashlib
import itertools
import json
from typing import Any
from uuid import uuid4

from app.blockchain.canonical import LEDGER_INPUT_FIELDS
from app.blockchain.gateway import (
    GatewayError,
    LedgerAnchor,
    LedgerHealth,
    SubmitResult,
    TransactionLookup,
)
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tests.db.m6_helpers import (
    accept_case,
    scalar,
    submitted_application,
    submitted_survey,
    transition_event,
)


async def register_case(
    conn: AsyncConnection, origin: tuple[float, float], *, land_use: str = "RESIDENTIAL"
) -> dict[str, str]:
    """Drive a synthetic case to REGISTERED through the guarded path (as M6 does)."""
    app = await submitted_application(conn, f"m7-citizen-{uuid4().hex[:6]}")
    survey = await submitted_survey(conn, app, origin)
    review = await accept_case(conn, app, survey)
    parcel = await scalar(
        conn,
        """
        INSERT INTO parcels (parcel_ref, district_id, geometry, measurement_srid, status,
                             land_use, tenure_type, source_survey_id,
                             registration_application_id, data_origin, created_by_subject,
                             registered_at, registered_by_subject)
        SELECT 'SL-WAU-' || lpad(nextval('parcel_ref_seq')::text, 6, '0'), a.district_id,
               ST_Multi(r.accepted_geometry), 32628, 'REGISTERED', :land_use, 'FREEHOLD',
               r.survey_id, a.id, 'SYNTHETIC_TEST', 'm7-officer', now(), 'm7-officer'
          FROM survey_reviews r JOIN registration_applications a ON a.id = r.application_id
         WHERE r.id = CAST(:r AS uuid)
        RETURNING id
        """,
        {"r": review, "land_use": land_use},
    )
    decision = await scalar(
        conn,
        """
        INSERT INTO registration_decisions
            (application_id, decision, application_version, survey_review_id, survey_id,
             parcel_id, interest_type, final_validation_report, decided_by_subject,
             idempotency_key, request_sha256)
        SELECT CAST(:a AS uuid), 'APPROVED', 5, CAST(:r AS uuid), CAST(:s AS uuid),
               CAST(:p AS uuid), 'FREEHOLD_SOLE', '{}'::jsonb, 'm7-officer', :k, repeat('b', 64)
        RETURNING id
        """,
        {"a": app, "r": review, "s": survey, "p": str(parcel), "k": f"approve-{uuid4()}"},
    )
    person = await scalar(
        conn,
        "SELECT applicant_person_id FROM registration_applications WHERE id = CAST(:a AS uuid)",
        {"a": app},
    )
    await conn.execute(
        text(
            """
            INSERT INTO ownership_interests
                (parcel_id, person_id, interest_type, start_date, source_event,
                 created_by_subject, registration_decision_id)
            VALUES (CAST(:p AS uuid), CAST(:person AS uuid), 'FREEHOLD_SOLE', current_date,
                    'INITIAL_REGISTRATION', 'm7-officer', CAST(:d AS uuid))
            """
        ),
        {"p": str(parcel), "person": str(person), "d": str(decision)},
    )
    await conn.execute(
        text(
            "UPDATE registration_applications SET status = 'REGISTERED', "
            "registered_parcel_id = CAST(:p AS uuid) WHERE id = CAST(:a AS uuid)"
        ),
        {"a": app, "p": str(parcel)},
    )
    await transition_event(conn, app, "SURVEY_ACCEPTED", "REGISTERED", "REGISTRATION_APPROVED")
    return {"app": app, "parcel": str(parcel), "decision": str(decision), "survey": survey}


def _err(classification: str, retryable: bool, submitted: str = "NO") -> GatewayError:
    return GatewayError(
        classification,
        retryable=retryable,
        submitted=submitted,  # type: ignore[arg-type]
        detail=f"test double: {classification}",
    )


class FakeLedger:
    """TEST-ONLY BlockchainGateway double with scriptable failures."""

    channel = "landchannel"
    chaincode = "landregistry"

    def __init__(self) -> None:
        self.anchors: dict[str, dict[str, Any]] = {}
        self.blocks = itertools.count(10)
        self.tx_blocks: dict[str, int] = {}
        self.submit_calls = 0
        self.write_count = 0
        self.get_failures: list[GatewayError] = []
        self.submit_failures: list[GatewayError] = []
        #: Commit for real, then lose the response (the unknown-outcome case).
        self.lose_next_response = False

    # -- helpers ----------------------------------------------------------
    @staticmethod
    def unavailable() -> GatewayError:
        return _err("PEER_UNAVAILABLE", True)

    @staticmethod
    def invalid() -> GatewayError:
        return _err("CHAINCODE_VALIDATION", False)

    def plant(self, ledger_input: dict[str, str], **override: str) -> str:
        """Put an anchor on the fake ledger directly (e.g. a conflicting one)."""
        record = {**ledger_input, **override}
        tx = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
        self.anchors[record["anchorId"]] = {
            **record,
            "docType": "registrationAnchor",
            "txId": tx,
            "txTimestamp": "2026-10-24T08:00:00.000Z",
            "submitterMspId": "NLAMSP",
        }
        self.tx_blocks[tx] = next(self.blocks)
        return tx

    # -- BlockchainGateway ----------------------------------------------------
    async def health(self) -> LedgerHealth:
        return LedgerHealth(ok=True, detail="test double", contract_version="1.0.0")

    async def get_anchor(self, anchor_id: str) -> LedgerAnchor | None:
        if self.get_failures:
            raise self.get_failures.pop(0)
        record = self.anchors.get(anchor_id)
        return LedgerAnchor.from_record(record) if record else None

    async def submit_anchor(self, ledger_input_json: str) -> SubmitResult:
        self.submit_calls += 1
        if self.submit_failures:
            raise self.submit_failures.pop(0)
        data = json.loads(ledger_input_json)
        assert set(data) == set(LEDGER_INPUT_FIELDS)
        existing = self.anchors.get(data["anchorId"])
        if existing is not None:
            if all(existing[f] == data[f] for f in LEDGER_INPUT_FIELDS):
                return SubmitResult(
                    transaction_id=uuid4().hex + uuid4().hex,
                    block_number=next(self.blocks),
                    validation_code="VALID",
                    outcome="ALREADY_ANCHORED",
                    anchor=LedgerAnchor.from_record(existing),
                )
            raise _err("ANCHOR_CONFLICT", False)
        tx = self.plant(data)
        self.write_count += 1
        if self.lose_next_response:
            self.lose_next_response = False
            raise _err("UNKNOWN_OUTCOME", True, "UNKNOWN")
        return SubmitResult(
            transaction_id=tx,
            block_number=self.tx_blocks[tx],
            validation_code="VALID",
            outcome="ANCHORED",
            anchor=LedgerAnchor.from_record(self.anchors[data["anchorId"]]),
        )

    async def lookup_transaction(self, transaction_id: str) -> TransactionLookup:
        block = self.tx_blocks.get(transaction_id)
        return TransactionLookup(
            transaction_id=transaction_id,
            found=block is not None,
            valid=True if block is not None else None,
            validation_code="VALID" if block is not None else None,
            block_number=block,
        )

    async def parcel_history(self, parcel_id: str) -> list[dict[str, Any]]:
        return [a for a in self.anchors.values() if a["parcelId"] == parcel_id]

    async def list_anchors(
        self, page_size: int, bookmark: str = ""
    ) -> tuple[list[LedgerAnchor], str]:
        return [LedgerAnchor.from_record(a) for a in self.anchors.values()][:page_size], ""
